// Read-only mesh inspection. The locally bundled loaders are fetched only on first use.
let library;
const formats=new Set(['stl','obj','glb','3mf']);

function disposeModel(object) {
  const geometries=new Set(), materials=new Set(), textures=new Set();
  object?.traverse(node=>{
    if(node.geometry) geometries.add(node.geometry);
    for(const material of Array.isArray(node.material)?node.material:[node.material]) {
      if(!material) continue;
      materials.add(material);
      for(const value of Object.values(material)) if(value?.isTexture) textures.add(value);
    }
  });
  for(const geometry of geometries) geometry.dispose();
  for(const material of materials) material.dispose();
  for(const texture of textures) { texture.dispose(); texture.source?.data?.close?.(); }
}

function checkGLB(buffer) {
  const view=new DataView(buffer);
  if(buffer.byteLength<20 || view.getUint32(0,true)!==0x46546c67 || view.getUint32(4,true)!==2 || view.getUint32(8,true)!==buffer.byteLength || view.getUint32(16,true)!==0x4e4f534a) {
    throw new Error('This file is not a valid GLB 2.0 model.');
  }
  const length=view.getUint32(12,true);
  if(length>buffer.byteLength-20) throw new Error('This GLB file is incomplete.');
  const json=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,length)));
  const compressed=['KHR_draco_mesh_compression','EXT_meshopt_compression','KHR_meshopt_compression','KHR_texture_basisu'];
  if((json.extensionsUsed || []).some(ext=>compressed.includes(ext))) throw new Error('This GLB uses compressed geometry or textures. Export an uncompressed GLB for the browser preview.');
  for(const item of [...(json.buffers || []),...(json.images || [])]) {
    if(item.uri && !item.uri.startsWith('data:')) throw new Error('This GLB references separate files. Export a self-contained GLB with embedded geometry and textures.');
  }
}

export async function mountModel(container, buffer, type, isCurrent=()=>container.isConnected) {
  if(!formats.has(type)) throw new Error('This model format is not supported by the preview.');
  if(buffer.byteLength>80_000_000) throw new Error('This model exceeds the 80 MB preview limit.');
  if(!buffer.byteLength) throw new Error('This model file is empty.');
  if(type==='glb') checkGLB(buffer);
  const T=await (library ||= import('./vendor/model-viewer.min.js').catch(error=>{library=null;throw error;}));
  if(!isCurrent()) return ()=>{};
  let object, renderer, controls, observer, frame=0, disposed=false, schedule=()=>{};
  const events=new AbortController();
  function dispose() {
    if(disposed) return;
    disposed=true;
    observer?.disconnect(); cancelAnimationFrame(frame); events.abort();
    controls?.dispose(); disposeModel(object);
    renderer?.dispose(); renderer?.forceContextLoss();
  }
  try {
    const manager=new T.LoadingManager();
    const resourceErrors=[];
    manager.onError=url=>resourceErrors.push(url);
    // Models may use embedded resources, never arbitrary network or project-file URLs.
    manager.setURLModifier(url=>{
      if(/^(data:|blob:)/.test(url)) return url;
      throw new Error('This model needs separate resources. Use a self-contained GLB for a textured preview.');
    });
    manager.onLoad=()=>schedule();
    if(type==='stl') {
      const geometry=new T.STLLoader(manager).parse(buffer);
      object=new T.Mesh(geometry,new T.MeshStandardMaterial({color:0xa2b39a,roughness:.75,side:T.DoubleSide}));
    } else if(type==='obj') {
      object=new T.OBJLoader(manager).parse(new TextDecoder().decode(buffer));
      const neutral=new T.MeshStandardMaterial({color:0xa2b39a,roughness:.75,side:T.DoubleSide});
      object.traverse(node=>{if(node.isMesh){for(const m of Array.isArray(node.material)?node.material:[node.material])m?.dispose();node.material=neutral;}});
    } else if(type==='3mf') object=new T.ThreeMFLoader(manager).parse(buffer);
    else object=(await new T.GLTFLoader(manager).parseAsync(buffer,'')).scene;
    if(!isCurrent()) { dispose(); return ()=>{}; }
    if(resourceErrors.length) throw new Error('An embedded model resource could not be loaded. Export a self-contained model with standard PNG or JPEG textures.');

    let triangles=0, meshes=0;
    object.traverse(node=>{
      if(!node.isMesh) return;
      meshes++;
      const geometry=node.geometry, positions=geometry.getAttribute('position');
      if(!positions) throw new Error('This model has a mesh without vertices.');
      for(let i=0;i<positions.count;i++) {
        if(!Number.isFinite(positions.getX(i)) || !Number.isFinite(positions.getY(i)) || !Number.isFinite(positions.getZ(i))) throw new Error('This model contains invalid vertex coordinates.');
      }
      triangles+=(geometry.index?geometry.index.count:positions.count)/3*(node.isInstancedMesh?node.count:1);
      if(triangles>2_000_000) throw new Error('This model exceeds the two-million-triangle preview limit.');
      for(const material of Array.isArray(node.material)?node.material:[node.material]) material.side=T.DoubleSide;
    });
    const bounds=new T.Box3().setFromObject(object), dimensions=bounds.getSize(new T.Vector3());
    const size=Math.max(dimensions.x,dimensions.y,dimensions.z);
    if(!meshes || triangles<1 || bounds.isEmpty() || !Number.isFinite(size) || size<=0) throw new Error('This file does not contain a viewable mesh.');
    const center=bounds.getCenter(new T.Vector3()), model=new T.Group();
    // Normalize for stable navigation without changing any saved geometry or its unit values.
    const centered=new T.Group();centered.add(object);centered.position.copy(center).negate();
    model.add(centered);model.scale.setScalar(2/size);
    if(type==='stl' || type==='3mf') model.rotation.x=-Math.PI/2;
    const scene=new T.Scene();scene.add(model);
    const background=getComputedStyle(container).getPropertyValue('--soft').trim();
    scene.background=new T.Color(background || '#e9eee2');
    scene.add(new T.HemisphereLight(0xffffff,0x596352,2.5));
    const light=new T.DirectionalLight(0xffffff,3);light.position.set(3,5,4);scene.add(light);
    const fill=new T.DirectionalLight(0xffffff,1);fill.position.set(-3,1,-2);scene.add(fill);
    const camera=new T.PerspectiveCamera(40,1,.01,100);
    try { renderer=new T.WebGLRenderer({antialias:true,powerPreference:'low-power'}); }
    catch { throw new Error('Interactive 3D requires WebGL 2. Enable browser graphics acceleration or open the original file.'); }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1,2));renderer.outputColorSpace=T.SRGBColorSpace;
    renderer.toneMapping=T.ACESFilmicToneMapping;
    container.innerHTML='<div class="model-viewer"><div class="viewer-toolbar"><strong>3D preview</strong><button type="button" class="button" data-reset-view>Reset view</button></div><div class="viewer-stage"></div><p class="viewer-caption"></p><p class="viewer-note"></p></div>';
    const stage=container.querySelector('.viewer-stage'), canvas=renderer.domElement;
    canvas.tabIndex=0;canvas.setAttribute('aria-label','Interactive 3D model. Drag to rotate, scroll to zoom, Shift-drag or arrow keys to pan. Plus and minus zoom.');
    stage.append(canvas);
    controls=new T.OrbitControls(camera,canvas);controls.enableDamping=false;
    controls.minDistance=.05;controls.maxDistance=40;
    const caption=container.querySelector('.viewer-caption'), note=container.querySelector('.viewer-note');
    const units=type==='glb'?'meters':'model units';
    caption.textContent=`Drag to rotate · Scroll to zoom · Shift-drag to pan · ${[dimensions.x,dimensions.y,dimensions.z].map(n=>Number(n.toPrecision(4)).toLocaleString()).join(' × ')} ${units} · ${Math.round(triangles).toLocaleString()} triangle${triangles===1?'':'s'}`;
    note.textContent=type==='obj'?'Geometry preview with neutral shading. Separate OBJ material files are not loaded.':type==='3mf'?'Model geometry preview. Slicer settings, toolpaths and print readiness are reviewed in your slicer.':type==='glb'?'Embedded materials and textures are shown. The original file is unchanged.':'STL does not specify units. The original file is unchanged.';

    let fitted=false;
    const reset=()=>{
      const aspect=stage.clientWidth/Math.max(stage.clientHeight,1), halfFov=Math.PI/9;
      // Fit a bounding sphere so the whole assembly remains visible in narrow mobile previews.
      const sphereRadius=dimensions.length()/size;
      const distance=sphereRadius/Math.sin(Math.min(halfFov,Math.atan(Math.tan(halfFov)*aspect)))*1.1;
      controls.maxDistance=Math.max(40,distance*4);controls.target.set(0,0,0);
      camera.position.set(1,.7,1).normalize().multiplyScalar(distance);camera.near=Math.max(.001,distance/1000);camera.far=Math.max(100,distance*100);
      camera.updateProjectionMatrix();controls.update();schedule();
    };
    const draw=()=>{
      frame=0;if(disposed || !isCurrent()) return;
      const width=stage.clientWidth,height=stage.clientHeight;if(!width || !height) return;
      renderer.setSize(width,height,false);camera.aspect=width/height;camera.updateProjectionMatrix();
      if(!fitted){fitted=true;reset();}
      renderer.render(scene,camera);
      canvas.dataset.rendered='true';
    };
    schedule=()=>{if(!disposed && !frame)frame=requestAnimationFrame(draw);};
    controls.addEventListener('change',schedule);controls.listenToKeyEvents(canvas);
    canvas.addEventListener('pointerdown',()=>canvas.focus({preventScroll:true}),{signal:events.signal});
    canvas.addEventListener('keydown',event=>{
      if(!['+','=','-'].includes(event.key)) return;
      event.preventDefault();camera.position.sub(controls.target).multiplyScalar(event.key==='-'?1.15:1/1.15).add(controls.target);controls.update();schedule();
    },{signal:events.signal});
    canvas.addEventListener('webglcontextlost',event=>{
      event.preventDefault();if(disposed) return;
      caption.textContent='The browser lost its graphics context. Close and reopen this preview, or use Open original.';
    },{signal:events.signal});
    container.querySelector('[data-reset-view]').addEventListener('click',reset,{signal:events.signal});
    observer=new ResizeObserver(schedule);observer.observe(stage);schedule();
    return dispose;
  } catch(error) { dispose(); throw error; }
}
