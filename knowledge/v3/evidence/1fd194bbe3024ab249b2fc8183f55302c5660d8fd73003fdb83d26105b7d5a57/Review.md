# D3-R2 • reinforced camera bracket for the fixed SIDE station

**Digital preflight passed.** Use the [editable reinforced 3MF](Fixed-SIDE-D3R-reinforced-heel-brim.3mf) and [revised fit card](D3-R2-fit-card.pdf) as the two replacement attachments, not the diagnostic files. The two fingers share a post but are not joined at their screw seats. This addresses the Workshop’s handling concern without asking the camera board or its screws to absorb a pitch mismatch.

| Exact package | Value |
|---|---|
| Editable 3MF SHA-256 | `ec2944c74b5363c28bfdf86c23aadb900548db5a66c9cf21aa22e43a1d136a34` |
| Final native slice | [c11f44530ecf4d43a321b1cf5ed6d709](../bambu/workspace/slices/c11f44530ecf4d43a321b1cf5ed6d709/slice.json), from reopening the exact attachment as a project, revision `88bab571458344ebb5a26d521e984bda` |
| Estimate for **one** bracket | 46.46 g on plate, including support and brim. Plus 10 g startup, 3 g handling/waste, 4.65 g variation (10% of plate) = **64.11 g estimated, 10.89 g below 75 g**. Slicer time: 1 h 58 min, not a delivery forecast. |
| Release fields | [Package fields and recipient check](Preflight-fields.json); [saved vs effective settings, digests and material calculation](review/Binding.json). Validated locally; not dispatched. |

### What changed and what stayed fixed

Each root is **3.60 mm deep × 1.50 mm high** instead of 2.40 × 1.60. It thickens to the rear, not toward the board or into the gap between the arms. The taper ends 4.25 mm before each far pilot center. This adds 41% to root section area; the idealized beam estimates **0.83× the original vertical compliance and 0.38× the fore–aft compliance**. A given vertical correction may take more hand force; the screws must never be used to pull the arms into alignment. These are geometry comparisons, not measured strength or an approved force.

The far post still supplies common lateral adjustment and each far seat its own vertical adjustment. All three Ø2.60 annular faces, the Ø1.75 through-pilots with tapered entries and 3.40 mm receiver depth are unchanged. The M2 × 5 stack still gives 0.60 mm nominal tip projection, with 2.05 mm full-thread overlap in the retained adverse stack against a 1.60 mm minimum. The level landscape pose, 115 mm pupil height, 550 mm working distance and foot are unchanged. CAD found no collision with the nominal board, lens, mated plug, 22 mm outboard lead corridor, three screw exits or front driver paths. No board was remeasured.

[Changed sections and CAD source](model/Revision.md) · [Independent section comparison](review/geometry-independent/verdict.md) · [Clearance witnesses](model/geometry-checks.json) · [Original design and screw stack](../../physical-booth/direct3-4241777d/Decision.md) · [Preserved source hashes](source-sha256.txt).

### What the final toolpaths show

Bambu Studio 02.08.04.57, H2D 0.4 mm, Generic PETG, textured PEI. Rear heel edge down (62 mm build height), seats face up; 0.20 mm first and subsequent layers; 3 walls, 15% sparse infill. Arachne with 0.30 mm outer line, 60% minimum bead and 25% minimum feature. Snug normal automatic support from the plate only, small-overhang removal off, 0.20 mm top gap, 0.35 mm XY separation. The final file retains these overrides on reopen where they differ from the preset.

| Feature | Observed in the fresh slice |
|---|---|
| Pilots and rings | [All three receivers](final-checks/receivers.png) are open on every one of the 17 receiver layers (Z32.8–36.0), with no in-bore support. At Z36 all three ring outlines close: material at all 720 angles sampled at radius 1.18 mm. This is not a thread gauge. |
| Root and tip | [Layer views](final-checks/root-and-taper.png) show both roots grow continuously from the post, then taper into two distinct tips. [Longitudinal sections](final-checks/longitudinal.png) show the support interface stepping up under the roots (Z31.2) to the distal arms and boss backs (Z32.4), with the intended gap. The interface projects under 53–55% of the flat root sample patches and 44–56% of the six taper patches. It is not a solid layer bonded to a finger. |
| Support removal | The upper interfaces under the two far seats and the near seat trace back through support to the plate. From the sampled root, tip and boss interfaces the rearward extraction direction clears the model; there is no need to pry between the tips or through a pilot. Use the fit card’s locally backed, piecewise removal. Actual breakaway is unknown. |
| Plate contact | The inherited 8 mm outer brim left a **0.229 mm** calculated gap on the long heel faces. The final file keeps the width but sets brim gap and first-layer elephant-foot compensation to **0**. [Six straight-section probes](final-checks/brim-contact.json) now have **0.021 mm nominal bead overlap**, versus the [earlier slice](review/brim-initial.json). [First-layer layout](final-checks/foundation.png). This does not establish plate adhesion. Trim the heel flush and reject a rocking foot. |

[Final per-layer measurements](final-checks/path-metrics.json) bind G-code SHA-256 `ad7ef817a2cd883e3280f9b1fd339af5530c129d4d40c57400363ac855dddec6`. The native slice returned success with an empty plate-warning field. Its [headless log](../bambu/workspace/slices/c11f44530ecf4d43a321b1cf5ed6d709/studio.log) contains clipping, T-command and display diagnostics; the conclusions above use the actual deposited paths, not the return code alone.

**Next owner: Coordination.** Check that v1 is still unstarted before replacing its package on existing request `1fbf76be3b104ec0`. The pre-start comparison is the recipient’s own fresh Preview: brim against heel, stepped external support reaching both separate arms and boss backs, and three open pilots through to ring faces. If a run already started, obtain its outcome; do not send a retry. Printed strength, alignment force, intact threads, full ring bearing, cable-unloaded stability and actual fit remain unverified. Camera fitting is conditional on the empty-bracket pass. No physical work was requested here; attended capture is unchanged.
