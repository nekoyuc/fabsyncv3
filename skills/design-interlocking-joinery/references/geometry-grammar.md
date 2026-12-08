# Interlocking joinery geometry grammar

## Contents

- Core invariant
- Restraint primitives
- Coordinate and Boolean convention
- Fit and offsets
- Source-derived starting proportions
- Composition patterns
- Reconstruction discipline

## Core invariant

Design the joint so that it retains at least one intended assembly motion until a later feature deliberately removes it. Evaluate the final joint against six rigid-body degrees of freedom: translation along local X, Y, and Z plus rotation about X, Y, and Z.

A joint need not resist all six by itself. State whether glue, friction, a later rail, a cap, gravity, a fastener, or the larger assembly supplies the missing restraint.

## Restraint primitives

| Primitive | Primary geometric action | Usually leaves | Common risk |
|---|---|---|---|
| Shoulder or broad lap | Locate and carry compression/bearing | Slide or lift | Gaps, rocking, crushed edge |
| Straight tenon/tongue | Block two transverse translations; resist shear and rotation with shoulders | Insertion-axis withdrawal | Root shear, thin cheeks |
| Bridle/fork | Capture a member while exposing the joint | One insertion axis | Split prongs |
| Dovetail/hook/head | Block pullout normal to undercut | Slide along the undercut | Fragile neck, trapped cutter |
| Cross-lap/dap | Register crossing members and share thickness | Lift or slide | Lost net section, sharp roots |
| Groove/spline | Align edges and enlarge glue/bearing area | Axial slide | Weak groove wall, trapped panel |
| Pin/dowel/drawbore | Block slide or withdrawal across its axis | Rotation if used alone | Splitting, hole misalignment |
| Wedge | Remove play and add preload | Reverse wedge motion | Wedge splitting or creep |
| Key/cap/later member | Remove the last assembly escape | Intended disassembly path, if any | Impossible service access |
| Taper/lead-in | Guide and progressively seat | Motion toward stop | Self-lock before shoulders seat |

Use at least two separated bearing regions to resist racking. Do not assign every load to a narrow tenon root when a shoulder can carry bearing.

## Coordinate and Boolean convention

Create a joint-local frame:

- Set +X along the primary insertion or sliding direction.
- Set +Y across the interface width.
- Set +Z across thickness or normal to the principal shoulder.
- Record each member's grain, extrusion, or strongest material axis separately.

Create one nominal interface solid `I` in the seated state.

- Create the male feature from `I` by unioning it to, or retaining it from, the male blank.
- Create the female cutter from a face-aware offset of `I` plus bottom/process allowance.
- Subtract that cutter from the female blank.
- Keep shoulders and stop faces outside the clearance offset unless the process requires a finish allowance.

Use named datum planes, sketches, or construction geometry. Avoid references to transient Boolean edges that disappear when parameters change.

## Fit and offsets

Define `c` as clearance per mating side. Under the skill's default policy, keep the male nominal and apply `c` to the female once (positive `c` enlarges it; negative `c` requests interference):

- Rectangular opening width: `W_female = W_male + 2c`.
- Circular bore diameter: `D_female = D_pin + 2c`.
- Blind cut depth: `L_cut = L_engagement + c_depth`.
- Dovetail flank: offset the sloped face by `c` normal to that face; do not scale the trapezoid.

For a dovetail whose flank angle `a` is measured from the depth axis, the horizontal shift corresponding to a normal offset is `c / cos(a)` per side. Verify the convention used by the CAD tool before entering the value.

Use a different policy only when it is explicit, such as splitting allowance equally between male and female. Never combine a female-only allowance with a second male shrink.

Separate these quantities:

1. Functional clearance or interference.
2. Machine/process bias such as kerf, shrink, tool runout, or finish thickness.
3. Expected random variation.
4. Movement allowance for humidity or temperature.

Do not bury all four in one unexplained offset.

For a wedge, tusk, drawbore, or sliding key, separate guide clearance from locking contact. Apply clearance to entry/side guide faces, preserve the taper or bearing face that creates preload, and provide a reachable extraction end when disassembly is required.

## Source-derived starting proportions

Use these only as first-pass geometry for conventional wooden members. They recur in the calculation diagrams collected by the Sohu source; they are not standards and do not replace stock-, grain-, load-, or tool-specific design.

Let `S0` be host/member thickness, `B` a relevant member width, `D` dowel diameter, and `L` engagement or overlap.

| Feature | Source-derived starting point | Required follow-up |
|---|---|---|
| Centered tenon/mortise thickness | About `0.4 × S0` | Split remaining cheeks evenly; check both against minimum wall |
| Tenon or blind-mortise engagement | Roughly `0.3–0.8 × B`, depending on joint | Preserve an end wall and avoid bottoming out |
| Round dowel diameter | About `0.4 × S0` | Check edge distance, grain splitting, drill accuracy |
| Dowel length | Roughly `2.5–6 × D` | Allocate embedment to both members and add bottom clearance |
| Dowel surrounding material | At least about `2 × D` in the illustrated edge/end checks | Recalculate for load, grain, and actual member geometry |
| Repeated/multiple tongues | Individual widths near `0.2 × S0`; finer illustrated allocations use `0.14 × S0` | Divide residual cheeks/webs symmetrically and reject fragile slivers |
| Dovetail flank | About `10°` in the illustrated examples | Match cutter, stock, grain, and desired sliding/locking behavior |
| Dovetail neck/thickness ratio | About `0.85 × S0` in the illustrated examples | Check the narrow neck and host lips for short grain |
| Stepped scarf overlap | About `2.5–3 × S` | Verify bending/shear path and key placement |
| Illustrated scarf step | About `5/8 × S` | Treat as a source example, not a universal optimum |

Round proportions to process-real dimensions only after preserving minimum walls and tool access. Prefer simple rational dimensions that can be laid out, inspected, and reproduced.

## Composition patterns

### Axial insert, then transverse lock

Join scarfed or lapped members along one axis, align a cross opening, then insert a pin/key/wedge. Model two independent swept paths and reserve tool/hand access for the lock.

### Rails first, post second

Close two horizontal rails into a corner, then drop a post over their junction. Use this for zongjiao-style three-way corners. Resolve hidden rail-tenon overlap before cutting the post mortises.

### Embrace, then cap

Slide apron or shoulder pieces around a leg/post, then add a cap/rail that traps the protruding tenon. Verify that the cap can descend after the embracing parts seat.

### Drop, then slide

Lower headed pins through enlarged entries, then translate them under narrow slot lips. Model entry pocket, travel channel, pin head, neck, travel distance, and stop as separate parameters.

If service loads can drive the joint backward along the release direction, add an intentional accessible keeper, detent, wedge, or load-independent stop; do not rely on friction alone.

### Panel before frame closure

Insert a floating panel or batten into grooves before the last frame member closes. Maintain movement gaps and avoid glue across the full cross-grain perimeter.

### Multi-axis node

Stagger, shorten, fork, or interleave tenons so they do not occupy the same host volume. Section the host in all principal planes and measure the remaining core/web.

## Reconstruction discipline

Extract only what the evidence supports:

- Treat visible translations, rotations, seams, shoulders, and part count as observations.
- Treat hidden mortise depth, cutter radius, exact fit, grain, and unseen locks as inference.
- Reconstruct proportions parametrically; do not trace perspective-distorted pixels.
- Use repeated features, symmetry, tangent continuity, and final flush faces as constraints.
- Prefer the least elaborate hidden geometry compatible with every view.
- Identify schematic simultaneous closures and invent a last-joint strategy only when labeling it as a design adaptation.
