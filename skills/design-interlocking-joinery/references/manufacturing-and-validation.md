# Manufacturing and validation

## Contents

- Process adaptation
- Fit calibration
- Material and grain
- Digital validation gates
- Physical validation gates
- Evidence and release status

## Process adaptation

### Hand-cut wood

- Leave marking and fitting allowance on tenons; fit the male to the completed mortise.
- Provide flat, inspectable shoulders and avoid inaccessible internal corners.
- Align long, thin features with favorable grain and remove short-grain islands.
- Reserve chisel, saw, drill, and clamping access through the real assembly sequence.

### Router or CNC mill

- Replace impossible sharp internal corners with male fillets, dogbones/T-bones, or a planned secondary square-corner operation.
- Check cutter diameter, flute length, shank/collet collision, entry, ramp, and workholding.
- Match modeled dovetail angle to an available cutter and verify that the cutter can enter and exit.
- Avoid slivers narrower than the cutter, finish allowance, or reliable hold-down region.
- Separate design geometry from CAM compensation; do not bake an unknown controller offset into both.

### Laser-cut sheet

- Use measured kerf for the exact material, thickness, focus, and power settings.
- Add corner relief where square tabs meet kerf-rounded or heat-affected corners.
- Check stacked-layer registration, burn taper, tab accessibility, and whether assembly remains 2.5D.
- Orient fragile hooks and necks to avoid delamination along the sheet face.

### FDM or resin printing

- Orient primary tension and snap/neck loads away from weak layer separation when possible.
- Calibrate horizontal and vertical fits separately; holes, pins, and slots often exhibit different bias.
- Add lead-ins and elephant-foot relief at first-layer interfaces.
- Check bridging, trapped support, post-processing access, minimum printable wall, and repeated-cycle wear.
- Treat negative clearance as a compliant/snap-fit design that requires strain analysis, not as ordinary joinery clearance.

### Casting, molding, or formed materials

- Add draft, shrink, parting-line, ejection, and core-removal logic before calling an undercut manufacturable.
- Replace permanent undercuts with slides, split cores, inserts, or post-assembly keys when required.

## Fit calibration

Do not prescribe universal clearance. Use a coupon made with the same machine, toolpath/slicer, orientation, stock batch, finish, and environmental condition.

Build a coupon around the intended nominal interface:

1. Include at least five labeled clearance or interference steps spanning the likely fit.
2. Preserve the real feature depth, corner treatment, and orientation where practical.
3. Measure the produced male and female features, not only the CAD values.
4. Record insertion force, play, surface damage, and removal behavior.
5. Select the fit for its function: free slide, locational slide, hand press, permanent press, wedge preload, or adhesive gap.
6. Save the chosen per-side value and process conditions with the model.

Distinguish diametral clearance from per-side clearance. A bore 0.30 mm larger than a pin has 0.15 mm radial/per-side clearance.

## Material and grain

- Keep tenon roots, dovetail necks, key holes, and thin hooks away from short grain or severe grain runout.
- Preserve equal or intentionally asymmetric cheeks; explain asymmetry when load or assembly requires it.
- Avoid placing two deep mortises at the same level on adjacent faces without measuring the remaining diagonal core.
- Let solid-wood panels and breadboard fields move across grain. Capture them with grooves or selected pins rather than rigidly fixing the full width.
- Add moisture-conditioned physical testing when wood fit or strength matters.
- Check creep and relaxation for wedges, printed polymers, and repeated snap/sliding locks.

## Digital validation gates

### Geometry integrity

- Confirm every deliverable part is a separate closed solid or intentionally open manufacturing surface.
- Remove duplicate faces, zero-thickness contacts, self-intersections, and accidental non-manifold edges.
- Check nominal seated gaps and intended contact faces with section views and measurements.

### Assembly feasibility

- Start from separated parts and replay every insertion, rotation, drop, slide, and locking step.
- Check swept-volume collision continuously, not only at keyframes.
- Reserve hand, clamp, mallet, fastener, cutter, and service access.
- Reverse the sequence when disassembly is required.

### Constraint audit

- Test translation and rotation about all three local axes.
- Identify the feature responsible for each blocked motion.
- Label any motion resisted only by gravity, friction, glue, elastic strain, or the larger assembly.
- Verify that tolerance does not defeat the intended capture lip, pin head, or wedge contact.

### Section and wall audit

- Cut sections through every intersecting mortise and multi-member node.
- Measure cheeks, webs, host end walls, undercut lips, key-hole walls, and tenon-root area.
- Search for isolated slivers and acute reentrant corners.
- Check that finish, dogbones, reliefs, and bottom clearance have not consumed the remaining wall.

### Process audit

- Simulate or review tool access and stock setup for subtractive work.
- Review orientation, support, and layer direction for printing.
- Review kerf direction and tab order for laser cutting.
- Verify units, scale, normals, watertightness, and export tolerances in every released file.

## Physical validation gates

Use a staged test plan proportional to consequence:

1. Fit coupon.
2. Single-joint prototype in representative material.
3. Assembly-cycle test, including intended disassembly.
4. Static proof load in each governing direction.
5. Racking/torsion and repeated-cycle testing.
6. Environmental conditioning for humidity, temperature, finish, or UV as relevant.
7. Destructive test to observe the actual failure mode when strength matters.

Do not extrapolate a fit coupon into a strength claim.

## Evidence and release status

Use explicit status labels:

- **Concept:** topology and rough proportions only.
- **CAD-assembled:** final positions fit; no swept-path proof.
- **Digitally validated:** geometry, sections, and assembly paths checked.
- **Process-reviewed:** tool/orientation/kerf constraints reviewed for a named process.
- **Coupon-calibrated:** fit measured on the target process and material.
- **Prototype-tested:** representative joint physically assembled and tested.
- **Engineering-released:** qualified person approved documented loads, factors, material, process, and tests.

Report the highest status actually supported and list missing gates. Require qualified engineering for consequential load-bearing use.
