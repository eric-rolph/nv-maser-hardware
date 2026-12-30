# spec/change-requests: what a package found that it may not change itself

Owner packages: every package writes its own files; the closure packages `hw-head-close` and `hw-maser-close` enter the status of every request.

A package that finds a requirement not met, a contradiction, or a design that should change **files a change request and carries on with the value in force**. It never bends a model, a tolerance or a check to make its result fit, and it never edits the vendored design basis or a file of another package. The orchestrator decides the requests between two waves; a safety limit is never relaxed.

## The file

One file per request: `spec/change-requests/CR-<package>-<nn>.yaml`, with the key of the package and a number of two digits, counted per package from 01. All keys are required.

```yaml
id: CR-hw-head-mech-01          # the name of the file without .yaml
package: hw-head-mech            # the package that files it, a package of the plan
date: 2026-12-30                 # the day it was filed
kind: design                     # basis | design | plan
target: cad/assemblies/head_stack/head.stack.yaml
title: The stack from the skin to the magnet face does not close
finding: >-
  What was found, in words: which requirement is not met, or which two
  statements contradict each other.
evidence:
  - where: "cad/assemblies/head_stack/head.stack.yaml::stack:skin-to-magnet"
    shows: "what that case, record or file shows, with its numbers"
proposal: >-
  The change that is asked for, and the remedy that was checked or
  simulated for it.
touches: [REQ-PLT-004, REQ-RFC-002]   # requirements that the change touches; [] if none
status: open                     # open | accepted | declined | applied
```

| `kind` | Asks to change | `target` is |
|---|---|---|
| `basis` | a value or a requirement of the design basis | the key or the requirement id |
| `design` | a drawing, a board, firmware or a procedure | the file or the folder |
| `plan` | ownership or scope of the rebuild plan | the section or the path |

The numbers of this example are placeholders: no such request has been filed.

- **`evidence` is what can be looked up**: a case of the gate by its name, a record of the twin with its row, a file with its line. A request without evidence is not decided.
- **A new request has the status `open`.** The package that files it lists it in its final report as well; that is how it reaches the orchestrator. The status is changed only when the request is decided (`accepted`, `declined`) or carried out (`applied`).
- **A case that fails because of an open request stays failing.** There is no waiver in the gate and no entry in `tests/known_defects.yaml`.

## What the gate checks

`spec::change-requests` holds every file of this folder to the format: the name, the keys, a package of the plan, the kind, the status, evidence with `where` and `shows`, and `touches` naming requirements that the design basis has. It does not judge whether a request is right.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
