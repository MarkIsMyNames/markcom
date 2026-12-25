"""Recursion through other functions, in any file; SafeLint finds only a function calling itself."""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import Final, override

from tree_sitter import Node

from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.syntax import (
    NAME,
    SourceFile,
    calls,
    functions,
    node_text,
    qualified_name,
    start_line,
)

IMPL_RUST: Final = "impl_item"
OWNER_TYPES: Final = frozenset({IMPL_RUST, "trait_item", "class_specifier", "struct_specifier"})
MACRO_RUST: Final = "macro_invocation"
# not the arrow of `pool->take`
GENERICS: Final = re.compile(r"(::)?<.*(?<!-)>", re.DOTALL)
QUALIFIED: Final = re.compile(r"(\w*)\s*(::|->|\.)\s*(~?\w+)$")
OWN: Final = frozenset({"self", "Self", "this"})
PATH_SEPARATOR: Final = "::"
FREE: Final = ""


@dataclass(frozen=True, order=True)
class Function:
    path: str
    # the type a method belongs to
    owner: str
    name: str

    @override
    def __str__(self) -> str:
        return PATH_SEPARATOR.join(filter(None, (self.owner, self.name)))


def _split(name: str) -> tuple[str, str, str]:
    """The last qualifier, its separator and the bare name."""
    plain = GENERICS.sub("", name)
    qualified = QUALIFIED.search(plain)
    if qualified is None:
        return FREE, "", plain
    qualifier, separator, bare = qualified.groups()
    return qualifier, separator, bare


def _owner(function: Node) -> str:
    qualifier, _, _ = _split(qualified_name(function))
    current = function.parent
    while not qualifier and current is not None:
        if current.type in OWNER_TYPES:
            field = "type" if current.type == IMPL_RUST else NAME
            _, _, qualifier = _split(node_text(current.child_by_field_name(field)))
        current = current.parent
    return qualifier


def _called(caller: Function, call: str, named: Sequence[Function]) -> list[Function]:
    """The functions a call may reach."""
    qualifier, separator, _ = _split(call)
    if separator and qualifier not in OWN:
        if separator != PATH_SEPARATOR:
            # the receiver's type is unknown, so follow only a name one type has
            methods = [function for function in named if function.owner != FREE]
            return methods if len(methods) == 1 else []
        owned = [function for function in named if function.owner == qualifier]
        # else a module's or namespace's
        reached = owned or [function for function in named if function.owner == FREE]
    else:
        scopes = {caller.owner} if qualifier else {caller.owner, FREE}
        # else inherited
        reached = [function for function in named if function.owner in scopes] or list(named)
    # a file's own function hides another file's: C's statics
    return [function for function in reached if function.path == caller.path] or reached


def _cycles(call_graph: Mapping[Function, list[Function]]) -> Iterator[list[Function]]:
    while True:
        try:
            TopologicalSorter(call_graph).prepare()
        except CycleError as error:
            cycle: list[Function] = error.args[1]
            yield cycle
            # each function is called by the next: cut one call to find the other cycles
            call_graph[cycle[1]].remove(cycle[0])
        else:
            return


def check_indirect_recursion(sources: Sequence[SourceFile], project: Project) -> Iterator[Finding]:
    found = [
        (Function(source.path, _owner(node), name), node, source)
        for source in sources
        for node, name in functions(source.root)
    ]
    by_name: defaultdict[str, list[Function]] = defaultdict(list)
    for function, _, _ in found:
        by_name[function.name].append(function)
    call_graph: dict[Function, list[Function]] = {function: [] for function, _, _ in found}
    for caller, node, _ in found:
        for call, name in calls(node):
            if call.type == MACRO_RUST:
                continue
            _, _, bare = _split(name)
            reached = _called(caller, name, by_name[bare])
            call_graph[caller].extend(
                function
                for function in dict.fromkeys(reached)
                if function != caller and function not in call_graph[caller]
            )
    places = {function: (source, start_line(node)) for function, node, source in found}
    for cycle in _cycles(call_graph):
        first = min(cycle)
        if project.deviations.excuses(first.path, Check.INDIRECT_RECURSION):
            continue
        source, line = places[first]
        text = f"recursion through {' -> '.join(map(str, reversed(cycle)))}"
        yield source.finding(Check.INDIRECT_RECURSION, line, text)
