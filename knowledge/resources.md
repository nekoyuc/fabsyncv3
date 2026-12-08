# Physical resources and stock

The shared resource register is `state/inventory.json` at the FabSync application
root. It applies across projects; project-specific resource limits and plans remain
in each project's framework.

This register and the resources recorded in it belong to v2. The earlier v1
register was used once to recover the filament-source reference; v2 does not
read it at runtime. V2's knowledge and team skills are independent local copies.

Resources are internal or external according to who provides them, independently
of where their records are hosted. Owned equipment and owned filament stock are
internal resources, including stock tracked in an online spreadsheet.

The register has two resource groups:

```text
internal_resources
  equipment
  consumables
    items
    reservations
    sources
external_resources
```

Equipment is reusable, while consumables have quantities and reservations.
`consumables.sources` links stock records maintained elsewhere, such as the
filament spreadsheet. External resources are outside suppliers or services.
The group determines the classification; entries need no repeated scope label.

## Existing equipment

**Bambu Lab H2D — one owned printer**, identified by the user on October 30, 2026.
Include it among existing fabrication resources when assessing whether parts need
outsourcing or new equipment. Current availability, installed setup, condition and
project scheduling have not been checked by this registration.

Earlier project documentation describes one AMS and two installed 0.4 mm nozzles.
Those details are historical; consult the source linked in the equipment record
and verify the actual configuration when it matters to a proposed job. This record
does not establish print readiness, available materials or permission to start a job.

## Consumable stock

Filament quantities are maintained in the canonical online Google Sheet linked by
`internal_resources.consumables.sources.3d-printing-filament-stock` in the register. Consult that sheet
online; do not download, mirror or cache its stock rows. Its reference was restored
from the older FabSync register, without checking or copying its stock contents.

No local consumable quantities or reservations have been entered. Empty `items`
means no local stock records, not that filament is unavailable. Other consumables
can be recorded there when their actual quantities and units are known.

## External resources

[Wood Sources in Bay Area](https://docs.google.com/document/d/1hsOSfxT90sfjXJu5oSjE0uCSsCAPnDoZ_J23Y6BnRSM/edit?tab=t.0)
is the user-supplied external sourcing list. It includes wood and lumber suppliers,
paints, and reclaimed furniture or wood. The document was read on October 30,
2026; consult it as a starting point and verify current offerings and terms with
the supplier when relevant. Listed suppliers do not represent owned materials or
equipment. The register retains the online reference rather than a competing copy
of the directory.
