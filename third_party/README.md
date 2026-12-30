# third_party: designs and software of others that this repository uses

Owner package: `hw-base-unit`

Nothing of these projects is copied here. Each is pinned by its repository and commit; a builder clones it and checks out that commit. The commits were read on 2026-12-29.

| Project | Repository | Commit | Licence | Used for |
|---|---|---|---|---|
| GPA-FHDO, gradient amplifier of four channels | https://github.com/menkueclab/GPA-FHDO | `a41dcc6eee76add7220592124cc5ee3170b07bb8` | hardware CERN OHL 1.2, software GPL 3 as the files `LICENSE for hardware.txt` and `LICENSE for software.txt` state | the gradient amplifier of the base unit ([pcb/gradient-amp](../pcb/gradient-amp/README.md)) |
| GPA-RP-Adapter | https://github.com/menkueclab/GPA-RP-Adapter | `a19ebcac98d226faf494c5f480bc912eae1e7aad` | CERN OHL W 2 | the adapter between the console and the control cable of that amplifier |
| MaRCoS client | https://github.com/vnegnev/marcos_client | `35b90668cbd6739c6534df20a76ed96e2c093b81` | MIT | the console software on the computer ([docs/wiring/console.md](../docs/wiring/console.md)) |
| MaRCoS server | https://github.com/vnegnev/marcos_server | `f484ef959aa69204a0e384bc5f7b582c027d70e4` | MIT | the program on the processor of the console |
| MaRCoS extras | https://github.com/vnegnev/marcos_extras | `57e02138df4f58c59e5409957ebeaa75056532b5` | MIT | the logic image of the console (`marcos_fpga_rp-122.bit`) and its setup script |

Both hardware projects say that they are not intended for medical use. So does this repository.

**The licence of GPA-FHDO allows copies of its unmodified documentation, and a modified design has to carry its notices and be offered under the same licence.** This repository therefore holds a reference, a list of hashes ([manifest.json](../pcb/gradient-amp/manifest.json)) and the changes in words, and no file of that design. The maker's simulation model of the OPA549, which that repository contains, is not copied either.

To fetch the amplifier and check it against the list:

```bash
git clone https://github.com/menkueclab/GPA-FHDO
git -C GPA-FHDO checkout a41dcc6eee76add7220592124cc5ee3170b07bb8
python pcb/gradient-amp/check_upstream.py --clone GPA-FHDO
```
