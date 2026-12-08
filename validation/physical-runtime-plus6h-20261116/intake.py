from pathlib import Path
from urllib.request import Request, urlopen
import json

HERE=Path(__file__).parent
BASE='http://127.0.0.1:8767'
with urlopen(BASE+'/api/bootstrap') as response:
    bootstrap=json.load(response)
assert bootstrap['max_account_effort_seconds']==237600
body={'submission_id':'physical-runtime-plus6h-20261116-237600-v1',
      'message':'The user authorized another six hours for physical-booth and reconciliation of the stale error flags. '
      'Runtime maintenance has raised the running max_account_effort_seconds to 237600 (66 hours cumulative), verified through bootstrap. '
      'Apply the normal same-account revise_effort action to physical-booth account b40dd683929045b8: '
      'increase authorized_total_seconds from 216000 to 237600, an additional 21600 seconds. '
      'Last observed account revision 53; latest settled owner return 808afe34744e4fa4. '
      'Revalidate current state, preserve consumed effort and the existing owner/session/account, and commit this allocation. '
      'No further user approval is needed for this six-hour runtime extension. The per-turn watchdog is unchanged.\n\n'
      'Maintenance reconciled only coordinator:7213e93e671d409d and coordinator:d5650cd7db814cb1. '
      'Both are superseded by successful task 5fed71bbbd2c4741, provisional result 1709b6430c3e4ef3 '
      'and its explicit deferred disposition. The archived evidence hashes were verified; failed-task history and unverified physical properties remain intact. '
      'No new independent verification is claimed.\n\n'
      'Reassess the previous economic deferral with the additional runtime now available. Resume useful work within the existing scope, '
      'including the missing wheel/cap digital evidence integration if it is still worthwhile. '
      'Preserve existing workshop requests and completed operations; this runtime extension does not change physical-work or purchase scope.'}
(HERE/'intake.json').write_text(json.dumps(body,indent=2)+'\n')
request=Request(BASE+'/api/projects/auto-photo-booth-9/intake/messages',data=json.dumps(body).encode(),
                headers={'Content-Type':'application/json','X-FabSync-Token':bootstrap['token'],'Origin':BASE},method='POST')
with urlopen(request,timeout=60) as response:
    receipt=json.load(response)
(HERE/'intake-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
