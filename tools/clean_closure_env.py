#!/usr/bin/env python3
"""Clean-room inner-VM closure/environment planner for umber-finch.

Re-implemented from scratch; used the upstream closure_env.py only as
documentation of the VM environment model.  Operates purely on decoded inner
VM instructions (mem + funcs_meta + const_strings produced by clean_extract.py)
and never executes wasm or bytecode.

Model (from the VM instruction set):
  * ctx[0] is the function's incoming environment pointer.
  * ENV_ALLOC_22/91 dst,parentSlot,count allocates a fresh block E with
    E.parent = ctx[parentSlot] and stores E into slot dst.
  * MAKE_CLOSURE fChild,envSlot => child's incoming environment is ctx[envSlot].
  * UPVALUE_GET/SET b0,b1,b2 => walk b1 parent links from ctx[b0] (or incoming
    env when b0==0), then access cell b2 in the resulting block.

Outputs a JSON closure plan: creator tree, env allocations, resolved upvalue
cells (owner function, dst env slot, cell index), per-function cell local
names, ClosureVarDefs capture lists, and loop-allocated env initialization
items.

CLI:
  clean_closure_env.py --mem mem.bin --meta funcs_meta.json \
      --strings const_strings.json --out closure_plan.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clean_vm_disasm import decode_instruction  # noqa: E402


def decode_all_functions(mem, meta, strings):
    funcs = {}
    for m in meta:
        f = m["f"]
        pc = m["codeStart"]
        end = m["end"]
        instrs = []
        while pc < end:
            ins = decode_instruction(mem, pc, strings)
            instrs.append(ins)
            pc += ins["size"]
        if pc != end:
            raise ValueError(f"function f{f} misaligned: pc={pc:#x} != end={end:#x}")
        funcs[f] = {"meta": m, "instrs": instrs}
    return funcs


def build_closure_plan(mem, meta, strings):
    funcs = decode_all_functions(mem, meta, strings)

    # --- pass 1: env allocations, closure creation edges, back edges --------
    env_allocs = {f: {} for f in funcs}          # f -> dst -> {count,parentSlot,pc}
    creator = {}                                 # child -> (parent, envSlot, pc)
    children = {f: [] for f in funcs}
    back_edges = {f: [] for f in funcs}

    for f, fd in funcs.items():
        for ins in fd["instrs"]:
            mn = ins["mnem"]
            b = ins.get("b", [])
            if mn == "ENV_ALLOC_22":
                dst, ps, cnt = b[0] ^ 213, b[1] ^ 213, b[2] ^ 213
                env_allocs[f][dst] = {"count": cnt, "parentSlot": ps, "pc": ins["pc"]}
            elif mn == "ENV_ALLOC_91":
                dst, ps, cnt = b[0] ^ 65, b[1] ^ 65, b[2] ^ 65
                env_allocs[f][dst] = {"count": cnt, "parentSlot": ps, "pc": ins["pc"]}
            elif mn == "MAKE_CLOSURE":
                child = ins["targetFunc"]
                env_slot = b[2] ^ 26
                if child in creator:
                    raise ValueError(f"function f{child} has multiple MAKE_CLOSURE creators")
                creator[child] = (f, env_slot, ins["pc"])
                children[f].append(child)
            if mn in ("JMP", "JMP_IF_NOT_UNDEF", "JMP_IF_TRUE", "JMP_IF_FALSE",
                      "JMP_IF_NULLISH", "FOR_ITER", "SET_TRY"):
                tgt = ins.get("target")
                if isinstance(tgt, int) and handle_back_edge_ok(ins):
                    if tgt <= ins["pc"]:
                        back_edges[f].append((tgt, ins["pc"]))
    for f in children:
        children[f].sort()

    # --- incoming environment resolution -----------------------------------
    incoming_cache = {}

    def resolve_incoming(f):
        if f in incoming_cache:
            return incoming_cache[f]
        seen = set()
        cur = f
        result = None
        while True:
            if cur == 0:
                result = None
                break
            if cur in seen:
                raise ValueError(f"cycle resolving incoming env at f{cur}")
            seen.add(cur)
            if cur not in creator:
                raise ValueError(f"f{cur} is not created by MAKE_CLOSURE")
            pf, env_slot, _ = creator[cur]
            if env_slot != 0:
                result = ("LOCAL", pf, env_slot)
                break
            cur = pf
        incoming_cache[f] = result
        return result

    def env_parent(env_ref):
        if env_ref is None:
            return None
        kind, f, dst = env_ref
        if kind != "LOCAL":
            raise ValueError("bad env ref")
        if dst not in env_allocs[f]:
            raise ValueError(f"f{f} env slot {dst} has no ENV_ALLOC")
        ps = env_allocs[f][dst]["parentSlot"]
        if ps == 0:
            return resolve_incoming(f)
        return ("LOCAL", f, ps)

    # --- resolve all UPVALUE_GET/SET ---------------------------------------
    resolved_uv = {}                # pc -> (owner_f, dst, cell)
    per_f_uv_cells = {f: set() for f in funcs}
    uv_errors = []
    for f, fd in funcs.items():
        for ins in fd["instrs"]:
            mn = ins["mnem"]
            if mn not in ("UPVALUE_GET", "UPVALUE_SET"):
                continue
            salt = 126 if mn == "UPVALUE_GET" else 141
            b0, b1, b2 = (ins["b"][0] ^ salt, ins["b"][1] ^ salt, ins["b"][2] ^ salt)
            try:
                base = resolve_incoming(f) if b0 == 0 else ("LOCAL", f, b0)
                cur = base
                for _ in range(b1):
                    cur = env_parent(cur)
                if cur is None:
                    raise ValueError("null env while walking parent chain")
                _, owner_f, dst = cur
                resolved_uv[ins["pc"]] = (owner_f, dst, b2)
                per_f_uv_cells[f].add((owner_f, dst, b2))
            except Exception as e:
                uv_errors.append({"f": f, "pc": ins["pc"], "mnem": mn,
                                  "error": str(e)})

    # --- per-function local slots for referenced cells ---------------------
    referenced_cells = {f: set() for f in funcs}
    for (owner_f, dst, ci) in resolved_uv.values():
        referenced_cells[owner_f].add((dst, ci))

    cell_start = {}
    cell_loc = {}
    loc_names = {}
    for f, fd in funcs.items():
        num_slots = fd["meta"]["hdr"][1]
        cs = num_slots + 8 + 400
        cell_start[f] = cs
        loc_names[f] = {}
        for k, (dst, ci) in enumerate(sorted(referenced_cells[f])):
            lc = cs + k
            cell_loc[(f, dst, ci)] = lc
            loc_names[f][str(lc)] = f"ev{dst}_{ci}"

    # --- closure tree rooted at f0 (top-down) ------------------------------
    creator_of = {f: creator[f][0] for f in creator}
    order = [0]
    idx = 0
    while idx < len(order):
        cur = order[idx]
        idx += 1
        order.extend(children.get(cur, []))
    missing = sorted(set(funcs) - set(order))
    if missing:
        raise ValueError(f"functions not reachable from f0 in closure tree: {missing[:20]}")

    # --- ClosureVarDefs capture lists --------------------------------------
    subtree_ext = {f: set() for f in funcs}
    for f in order:
        for (o_f, dst, ci) in per_f_uv_cells[f]:
            if o_f == f:
                continue
            cell_key = (o_f, dst, ci)
            subtree_ext[f].add(cell_key)
            x = creator_of.get(f)
            while x is not None and x != o_f:
                subtree_ext[x].add(cell_key)
                x = creator_of.get(x)

    cv_defs = {}
    cv_index = {}
    for f in order:
        defs = []
        idx_map = {}
        parent_f = creator_of.get(f)
        for (o_f, dst, ci) in sorted(subtree_ext[f]):
            name = f"ev{dst}_{ci}"
            if o_f == parent_f:
                loc_in_owner = cell_loc[(o_f, dst, ci)]
                d = {"name": name, "isLocal": 1, "varIdx": loc_in_owner}
            else:
                if parent_f is None:
                    raise ValueError(f"f{f} needs external capture but has no parent")
                if name not in cv_index[parent_f]:
                    raise ValueError(f"parent f{parent_f} missing capture {name}")
                d = {"name": name, "isLocal": 0, "varIdx": cv_index[parent_f][name]}
            idx_map[name] = len(defs)
            defs.append(d)
        cv_defs[f] = defs
        cv_index[f] = idx_map

    # --- loop detection & env-init items -----------------------------------
    loop_env_pcs = set()
    for f, fd in funcs.items():
        for ins in fd["instrs"]:
            if ins["mnem"] in ("ENV_ALLOC_22", "ENV_ALLOC_91"):
                for lo, hi in back_edges[f]:
                    if lo <= ins["pc"] <= hi:
                        loop_env_pcs.add(ins["pc"])
                        break

    env_alloc_init = {}
    for f in funcs:
        for dst, ea in env_allocs[f].items():
            if ea["pc"] not in loop_env_pcs:
                continue
            items = []
            for ci in range(1, ea["count"]):
                lc = cell_loc.get((f, dst, ci))
                if lc is not None:
                    items.append({"op": "undefined"})
                    items.append({"op": "put_loc", "loc": lc})
            env_alloc_init[str(ea["pc"])] = items

    # --- assemble JSON plan ------------------------------------------------
    functions_out = []
    for f in sorted(funcs):
        n_params, n_slots, reserve, flags = funcs[f]["meta"]["hdr"]
        functions_out.append({
            "f": f,
            "numParams": n_params,
            "numSlots": n_slots,
            "reserve": reserve,
            "flags": flags,
            "creator": ({"parent": creator[f][0], "envSlot": creator[f][1],
                         "makeClosurePc": creator[f][2]} if f in creator else None),
            "children": children.get(f, []),
            "incomingEnv": (list(resolve_incoming(f)) if resolve_incoming(f) else None),
            "envAllocs": [
                {"dst": dst, "parentSlot": ea["parentSlot"], "count": ea["count"],
                 "pc": ea["pc"], "inLoop": ea["pc"] in loop_env_pcs}
                for dst, ea in sorted(env_allocs[f].items())
            ],
            "cellStart": cell_start[f],
            "locNames": loc_names[f],
            "cvDefs": cv_defs[f],
        })

    max_depth = 0
    depth = {0: 0}
    for f in order:
        for ch in children.get(f, []):
            depth[ch] = depth[f] + 1
            max_depth = max(max_depth, depth[ch])

    summary = {
        "functions": len(funcs),
        "closureTreeMaxDepth": max_depth,
        "makeClosureEdges": len(creator),
        "envAllocFunctions": sum(1 for f in env_allocs if env_allocs[f]),
        "envAllocTotal": sum(len(v) for v in env_allocs.values()),
        "loopEnvAllocPcs": sorted(loop_env_pcs),
        "upvalueInstructions": len(resolved_uv) + len(uv_errors),
        "upvaluesResolved": len(resolved_uv),
        "upvalueErrors": len(uv_errors),
        "cells": len(cell_loc),
        "cvDefsTotalEntries": sum(len(v) for v in cv_defs.values()),
        "maxCvDefsPerFunction": max((len(v) for v in cv_defs.values()), default=0),
    }
    return {
        "summary": summary,
        "uvErrors": uv_errors[:50],
        "resolvedUpvalues": {str(pc): list(v) for pc, v in sorted(resolved_uv.items())},
        "cellLoc": {f"{f}:{dst}:{ci}": loc for (f, dst, ci), loc in sorted(cell_loc.items())},
        "loopEnvAllocPcs": sorted(loop_env_pcs),
        "envAllocInitItems": env_alloc_init,
        "functions": functions_out,
    }


def handle_back_edge_ok(ins):
    # SET_TRY targets are exception handlers, not branch edges; reference
    # closure_env scans any instruction with a 'target' at or before its pc.
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mem", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--strings", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    mem = open(args.mem, "rb").read()
    meta = json.load(open(args.meta, "r", encoding="utf-8"))
    strings = json.load(open(args.strings, "r", encoding="utf-8"))
    plan = build_closure_plan(mem, meta, strings)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=1)
        f.write("\n")
    print(json.dumps(plan["summary"], indent=2))
    if plan["uvErrors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
