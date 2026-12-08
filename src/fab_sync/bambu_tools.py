"""Small FabSync contract over the pinned BambuStudio project's editing engine."""
from .mcp_protocol import Tool

S={'type':'string','minLength':1,'maxLength':4096}
ID={'type':'string','pattern':'^[a-f0-9]{32}$'}
SCOPES=['project','plate','object','volume','height_range','filament']
TARGET={'type':'object','properties':{'plate_index':{'type':'integer','minimum':1},'object_id':S,'volume_id':S,
        'min_z':{'type':'number'},'max_z':{'type':'number'},'filament_index':{'type':'integer','minimum':0}},'additionalProperties':False}
VALUES={'type':'object','minProperties':1,'maxProperties':64}


def obj(properties,required=()):return {'type':'object','properties':properties,'required':list(required),'additionalProperties':False}


def tools(executor=None):
    def tool(name,description,properties=None,required=(),read=False):
        def call(arguments):
            if executor is None:raise RuntimeError('Bambu Studio tools require the application-owned isolated launcher.')
            return executor(name,arguments)
        return Tool(name,description,obj(properties or {},required),call,
                    {'readOnlyHint':read,'destructiveHint':False,'openWorldHint':False})
    project={'project_id':ID,'revision':ID}
    return [
        tool('get_environment','Report the pinned Bambu Studio editing runtime, its binary hash, registered replay versions and supported digital editing limits. No personal GUI/profile or printer connection.',read=True),
        tool('list_profiles','Search bundled printer/process/filament profiles. These are digital presets, not proof of the actual printer or spool.',
             {'query':{'type':'string','maxLength':300},'kind':{'type':'string','enum':['machine','process','filament']},
              'offset':{'type':'integer','minimum':0,'maximum':10000},'limit':{'type':'integer','minimum':1,'maximum':50}},read=True),
        tool('list_options','Search supported settings, units, values, enum choices and scopes. The catalog is versioned and does not prove every combination is effective.',
             {'query':{'type':'string','maxLength':300},'scope':{'type':'string','enum':SCOPES},'offset':{'type':'integer','minimum':0,'maximum':10000},'limit':{'type':'integer','minimum':1,'maximum':50}},read=True),
        tool('open_project','Copy an owner-local saved .3mf, or import STL/OBJ with explicit machine, process and filament profile names/paths. Source is preserved. Returns project_id and revision; projects persist in this owner directory across agent invocations.',
             {'path':S,'machine_profile':S,'process_profile':S,'filament_profiles':{'type':'array','items':S,'minItems':1,'maxItems':16}},['path']),
        tool('inspect_project','Read saved project objects, volumes, instances, plates, bounds and revision history. Use returned IDs for edits. Does not inspect unsaved GUI state.',project,['project_id'],read=True),
        tool('get_settings','Read exact saved setting values and origin. Supply bounded keys; effective Studio-normalized settings are returned by slice_project.',
             {**project,'scope':{'type':'string','enum':SCOPES},'target':TARGET,'keys':{'type':'array','items':S,'minItems':1,'maxItems':64}},['project_id','keys'],read=True),
        tool('apply_settings','Validate an atomic settings batch and create a new revision. Pass the current head revision. Uses JSON numbers, booleans, arrays and enum values from list_options; vector settings need complete arrays. Invalidates stale slices; never overwrites source.',
             {**project,'changes':VALUES,'scope':{'type':'string','enum':SCOPES},'target':TARGET},['project_id','revision','changes']),
        tool('edit_regions','Create a new revision with rotation, support/seam face marks, box modifiers, height-range settings or layer heights. Native GUI brush/color painting is not provided. Use returned model IDs; inspect the saved result and re-slice after changes.',
             {**project,'edits':{'type':'array','minItems':1,'maxItems':32,'items':{'anyOf':[
                 obj({'action':{'const':'rotate'},'instance':{'type':'integer','minimum':0},'degrees_xyz':{'type':'array','items':{'type':'number'},'minItems':3,'maxItems':3}},['action','instance','degrees_xyz']),
                 obj({'action':{'const':'modifier_box'},'object_id':S,'bounds_mm':{'type':'array','items':{'type':'array','items':{'type':'number'},'minItems':3,'maxItems':3},'minItems':2,'maxItems':2},'changes':VALUES},['action','object_id','bounds_mm','changes']),
                 obj({'action':{'const':'remove_modifier'},'object_id':S,'volume_id':S},['action','object_id','volume_id']),
                 obj({'action':{'const':'height_range'},'target':TARGET,'changes':VALUES},['action','target','changes']),
                 obj({'action':{'const':'layer_heights'},'object_id':S,'profile':{'type':'array','minItems':2,'maxItems':1000,'items':{'type':'array','items':{'type':'number'},'minItems':2,'maxItems':2}}},['action','object_id','profile']),
                 obj({'action':{'const':'paint'},'resource_id':S,'face_indices':{'type':'array','items':{'type':'integer','minimum':0},'minItems':1,'maxItems':10000},'kind':{'enum':['support','seam']},'state':{'enum':['enforce','block','clear']}},['action','resource_id','face_indices','kind','state'])
             ]}}},['project_id','revision','edits']),
        tool('arrange_project','Use actual Bambu Studio automatic bed arrangement and ensure-on-bed to create a new saved revision. Rotation is about the project origin; arrange and inspect placement if it moves a model outside the build area. Preserves the source and reports saved geometry.',project,['project_id','revision']),
        tool('slice_project','Slice an exact saved revision with the current editing runtime. Supply retry_of_slice_id to run the recorded plate, source and verified runtime again. Returns runtime version/binary hash, exact input and export hashes, effective settings, time/filament estimates and warnings. No detached jobs or printer control.',
             {**project,'plate_index':{'type':'integer','minimum':0,'maximum':100},'timeout_seconds':{'type':'integer','minimum':10,'maximum':180},
              'retry_of_slice_id':ID},['project_id','revision']),
        tool('get_slice','Read an owner-local saved slice result by ID. A running record whose worker lock has been released becomes interrupted; it is never reported as a completed slice.',{'slice_id':ID},['slice_id'],read=True),
        tool('export_project','Export an editable revision, or its exact successful slice, to a new owner-local .3mf filename. destination must not exist. Slice ID must match the same project and revision.',
             {**project,'destination':S,'slice_id':ID},['project_id','revision','destination'])
    ]


NAMES=tuple(tool.name for tool in tools())
SCHEMAS={tool.name:tool.input_schema for tool in tools()}
