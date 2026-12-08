"""Small dependency review shared by isolated backend and browser fixtures."""
def plan(revision=0):
    return {'expected_revision':revision,'summary':'Camera imaging waits; material and support work can proceed independently.',
        'prerequisites':[{'key':'camera-arrival','title':'Report camera arrival and connection details',
            'owner':'Camera recipient — human team','owner_type':'human','authority_area':'external_commitment','status':'open',
            'action':'When the camera arrives, report it in Your attention and share the supplied cable/connector details. Do not connect or run it for this request.',
            'completion':'Arrival confirmed and a photo or description of the supplied data cable; explicitly name any unknown accessory.',
            'when':'When the shipment arrives; delivery date is unknown.','references':[]}],
        'workstreams':[
            {'key':'imaging','title':'Actual camera imaging baseline','status':'blocked',
             'prerequisite_keys':['camera-arrival'],'reason':'Actual camera images require the physical camera.',
             'next_step':'Recipient reports arrival; orchestrator reviews evidence and scopes the camera check.'},
            {'key':'materials','title':'Booth material and background comparison','status':'ready',
             'prerequisite_keys':[],'reason':'A bounded comparison can use explicit optical and loading assumptions.',
             'next_step':'Compare practical materials and assembly options in one bounded review.'},
            {'key':'supports','title':'Support stability concept','status':'deferred',
             'prerequisite_keys':[],'reason':'Prioritize the material envelope first to avoid duplicating its geometry assumptions.',
             'next_step':'Review after the material comparison returns; retain parametric load assumptions.'}]}
