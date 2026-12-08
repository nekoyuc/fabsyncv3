# Platter on the prepared plywood panel
**Rule out the 950 × 620 × 18 mm solid panel as a drop-in with the retained drive and motion bay.** The motor needs **42.5 mm** below the platter underside; the panel on the modeled 20 mm feet leaves **31 mm**. Shorter feet alone do not solve the motion-bay conflict. This rejects a packaging arrangement, not the material. Keep the platter surface at **Z75** and leave the **450 mm external loading lane** clear.

[Dimensioned section and cable exit](section.svg) · [Dimensions and source identities](witness.json)

### Where the space goes

Desk = Z0; −Y is the loading side. The Ø330 platter occupies Z69–75, above a Ø218 bearing at Z55–67. The stationary liner occupies Z66–69 outside its Ø336 opening: a 3 mm radial reveal and a 6 mm step up to the platter. None of the proposal borrows the existing 50 mm handling lift (planning print top Z304.4; lifted top Z354.4).

| Retained envelope | Against the panel, Z20–38 |
|---|---|
| Covered azimuth motor, 53 × 49 × 41; Z26.5–67.5 | Bottom is **11.5 mm below** the panel top. Its outboard bounding corner also extends to R179.9 under the liner, where the top exceeds Z66 by 1.5 mm. Actual corner shape unknown. |
| Motion connector/strain relief, 36 × 22 × 20; Z36–56 | Lower 2 mm is in the panel. This is a reservation on the **stationary control bay**, not a dimensioned mated motor plug. |
| Covered motion bay, 184 × 113 × 49; Z19.5–68.5 | At (X83,Y−178) its bottom needs to be 18.5 mm below the panel top and its top enters the liner by 2.5 mm. |

On example **4 mm feet**, the panel top is Z22: the motor clears below by 4.5 mm, but the bay still needs 2.5 mm below the panel top. Even a panel flat on the desk offers only **48 mm** below the liner for the **49 mm** case, with no allowance for mounting. Raising the tray would change loading height; cutting a pocket is not a reversible adjustment.

### Mount, service and cable

The section shows one *trial* load path: platter hub → rotating race → fixed race → removable 3 mm carrier → four Ø16 spacers → panel → feet. Mount the motor's stationary reaction bracket to the carrier, not the rotating disk or removable liner. The 2 mm from bearing top to platter underside must be bridged by the actual hub attachment. The bolt pattern and running clearance are unknown.

Trial posts at (X±66,Y±99) leave ~3 mm in plan between a **Ø14 × 60 mm** vertical driver and the bearing envelope. Remove the empty platter and liner for access; counterhold the through-bolts beneath the **separately supported unloaded module**, not through the foot gap. A proposed backer, nut and thread projecting 8 mm need **at least 9 mm** under the panel with 1 mm desk clearance. The motor alone limits foot height to **8.5 mm** before any working clearance. No hole template or load rating follows from the section.

The motion landing ends at Y−249. The panel edge at Y−310 leaves 61 mm, or **56 mm** after a trial 5 mm edge reserve. A horizontal exit with 10 mm straight, R20 centreline bend and Ø6 jacket uses **33 mm**; it turns along −X to a jacket support, not out into the lane. This is an example, not the bend radius of the actual lead. Support both sides of the disconnect; keep the motor-side lead fixed clear of the rotating bearing and out of the loading path.

### Threshold for reconsideration

At the next base decision, Physical Booth can check **one dimensioned installed drive-and-bay section** against these limits, using actual part drawings or measurements when available:

- Record maximum local panel-top height **S** above the desk, including loaded feet, thickness and flatness. Measure down from the platter underside to the lowest motor, bracket, fixing or mated lead in its relaxed position. This complete depth plus clearance must be **≤69 − S** (31 mm at S38; **29 mm** with 2 mm clearance). Check upper corners against the bearing, rotating disk and Z66 liner at their actual radii.
- At the stationary bay, measure total installed height from its supporting face through its highest lid, plug or fixing. Mount and operating clearances plus that height must be **≤66 − S** where under the liner (28 mm at S38). From the motion landing's outer face measure the **greater** of the mated boot/bend projection and the plug withdrawal/latch-access sweep; it must stay within the **56 mm** reserved corridor in the illustrated route.
- Locate actual fixed-race holes, drive bracket, hub stack, nearest obstruction and backer depth. Check the selected driver fits on axis with platter removed, the backer clears the desk at the loaded foot height, and both plug ends can be reached without loading the cable.

Basis: [prepared-panel assumptions](../base-route-20261123/plywood-source.md), [loading datums](../fixed-stations-20261124/engineering.md), [platter, motor and case bounds](../desktop-static-support-20261118/native-readback.json), [connector bounds](../desktop-light-shield-20261118/native-readback.json). All clashes here are between digital reservations, not observations of hardware. No physical check or change to the fixture print request.
