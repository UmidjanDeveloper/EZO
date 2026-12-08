import * as T from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';

function orient(joint,pitch,yaw,roll) {
  joint.rotation.set(pitch,yaw,roll,'YXZ');
}
const material=(color,metalness=.55,roughness=.35)=>new T.MeshStandardMaterial({color,metalness,roughness});
export async function createPortrait(canvas, signal) {
  const response=await fetch('/humanoid/rig.glb',{signal});
  if(!response.ok) throw new Error('Humanoid model unavailable');
  const model=await new GLTFLoader().parseAsync(await response.arrayBuffer(), '');
  signal.throwIfAborted();
  const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'low-power'});
  const resize = () => {
    const size = Math.max(1, Math.min(720, Math.round(Math.min(canvas.clientWidth, canvas.clientHeight) * Math.min(2, devicePixelRatio))));
    renderer.setSize(size, size, false);
  };
  resize();
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  renderer.toneMapping=T.ACESFilmicToneMapping;
  const scene3=new T.Scene(), camera=new T.PerspectiveCamera(30,1,.05,30);
  camera.position.set(0,.10,6.55);camera.lookAt(0,-.23,0);
  const room=new RoomEnvironment(), pmrem=new T.PMREMGenerator(renderer);
  scene3.environmentIntensity=.70;const environment=pmrem.fromScene(room,.04);scene3.environment=environment.texture;
  room.dispose();pmrem.dispose();
  const light=(color,power,x,y,z)=>{
    const lamp=new T.DirectionalLight(color,power);lamp.position.set(x,y,z);scene3.add(lamp);
  };
  light(0xe6eaff,1.65,-4,5,4);light(0x75b3ff,.78,4,2,2);light(0x55dfff,3,0,3,-4);
  const pupil=material(0x110e0c,0,.22);
  function part(parent,geometry,mat,x,y,z){
    const obj=new T.Mesh(geometry,mat);obj.position.set(x,y,z);parent.add(obj);return obj;
  }
  // Small parts (pupil, highlight, tears) need far fewer segments than the eyeball.
  function oval(parent,mat,x,y,z,w,h,d,segments=32){
    const obj=part(parent,new T.SphereGeometry(1,segments,segments*3/4),mat,x,y,z);obj.scale.set(w,h,d);return obj;
  }
  const neck=new T.Group(), head=new T.Group();scene3.add(neck);neck.position.y=-.8;
  neck.add(head);head.position.y=.8;
  const pearl=material(0xafbbce,.42,.30);
  const black=material(0x151c26,.68,.32);
  const trim=material(0x758a9f,.8,.27);
  const torso=new T.Group();scene3.add(torso);
  oval(torso,black,0,-1.28,-.22,.43,.68,.36);
  for(let j=0;j<5;j++){
    const segment=part(torso,new T.CylinderGeometry(.23+j*.012,.25+j*.012,.095,40),trim,0,-1.50+j*.12,-.015);
    segment.scale.z=.86;
  }
  for(const side of [-1,1]){
    for(let i=0;i<3;i++){
      const tendon=new T.CatmullRomCurve3([new T.Vector3(side*(.34+i*.033),-.73,-.15+i*.075),
        new T.Vector3(side*(.30+i*.040),-1.23,-.13+i*.085),
        new T.Vector3(side*(.35+i*.024),-1.71,-.05+i*.04)]);
      part(torso,new T.TubeGeometry(tendon,20,.032,10,false),i===1?trim:black,0,0,0);
    }
    oval(torso,black,side*1.34,-2.05,-.22,.48,.42,.43);
    oval(torso,pearl,side*1.46,-2.04,-.22,.41,.42,.44);
  }
  const rows=[[.49,.42,-1.39],[.55,.47,-1.42],[.95,.48,-1.53],[1.27,.54,-1.66],
    [1.38,.58,-1.78],[1.38,.64,-2.12],[1.28,.66,-2.40]];
  const verts=[],indices=[];
  rows.forEach(([w,d,y],row)=>{
    for(let j=0;j<=80;j++){
      const t=j*Math.PI/40,front=Math.max(0,Math.cos(t));
      verts.push(w*Math.sin(t),y-.25*front*front,d*Math.cos(t)-.19);
      if(row&&j){const n=row*81+j;indices.push(n-82,n-81,n,n-82,n,n-1);}
    }
  });
  const shell=new T.BufferGeometry();
  shell.setAttribute('position',new T.Float32BufferAttribute(verts,3));shell.setIndex(indices);shell.computeVertexNormals();
  pearl.side=T.DoubleSide;part(torso,shell,pearl,0,0,0);
  head.add(model.scene);model.scene.updateMatrixWorld(true);
  const skin=model.scene.getObjectByName('head').children[0];
  // A texture in rest coordinates keeps the recessed display attached to the head.
  const atlas=document.createElement('canvas');atlas.width=768;atlas.height=512;
  const ctx=atlas.getContext('2d');ctx.scale(3,3);
  const folds=[
    'M119 16 C96 10 67 18 47 33 C22 52 11 84 16 111 C18 137 36 151 60 155 L103 161 Q119 163 119 145 Z',
    'M108 24 C84 24 93 44 81 48 S62 39 69 31',
    'M56 35 C42 50 49 62 62 65 S82 77 68 86 S53 101 63 113',
    'M36 58 C33 73 48 74 48 85 S28 94 31 111 Q32 123 45 125',
    'M103 42 C91 46 91 60 101 65 S113 78 102 88 S84 96 88 111',
    'M20 98 C26 88 37 84 32 75',
    'M41 145 C37 128 50 116 61 121 S78 141 91 138 S103 126 98 118',
    'M115 101 C105 100 95 104 101 112 S116 122 111 136',
    'M60 153 C56 142 63 135 69 138',
    'M81 158 C75 148 84 146 89 148'
  ];
  ctx.lineCap='round';ctx.lineJoin='round';
  for(let side=0;side<2;side++){
    ctx.save();if(side){ctx.translate(256,0);ctx.scale(-1,1);}
    const outline=new Path2D(folds[0]);
    ctx.fillStyle='#086779';ctx.shadowColor='#00eaff';ctx.shadowBlur=17;ctx.fill(outline);
    for(const path of folds){ctx.lineWidth=2.65;ctx.strokeStyle='#90fff3';ctx.stroke(new Path2D(path));}
    ctx.restore();
  }
  const display=new T.CanvasTexture(atlas);
  const glow={value:1};
  skin.material=pearl.clone();
  skin.material.envMapIntensity=.60;
  skin.material.onBeforeCompile=sh=>{
    sh.uniforms.display={value:display};sh.uniforms.power=glow;
    sh.vertexShader='varying vec3 rest;\n'+sh.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nrest=(position-vec3(5593.,9248.,9301.))*.000194938;');
    sh.fragmentShader='uniform sampler2D display;uniform float power;varying vec3 rest;\n'+sh.fragmentShader
      .replace('#include <color_fragment>',`#include <color_fragment>
        vec2 local=vec2(rest.x,-rest.z);
        vec2 uv=vec2(local.x/1.56+.5,(local.y-.59)/.75);
        vec4 circuit=texture2D(display,clamp(uv,0.,1.));
        float panel=step(0.,min(uv.x,uv.y))*step(max(uv.x,uv.y),1.)*smoothstep(-.13,.10,rest.y)*circuit.a;
        float arch=.46+.052*sin(clamp((abs(rest.x)-.12)/.46,0.,1.)*3.14159);
        float brow=exp(-pow((local.y-arch)/.018,2.)-pow(abs((abs(rest.x)-.35)/.22),6.));
        diffuseColor.rgb*=1.-.60*brow*smoothstep(.05,.35,rest.y);
        diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.005,.045,.075),panel);
      `).replace('#include <emissivemap_fragment>',`#include <emissivemap_fragment>
        totalEmissiveRadiance+=panel*power*vec3(circuit.r*.52,circuit.g*circuit.g*1.12,circuit.b*circuit.b*1.32);`);
  };
  model.scene.getObjectByName('teeth').children[0].material=material(0xb8bab7,.19,.43);
  const eyeParts=[];
  for(const name of ['eyeLeft','eyeRight']){
    const original=model.scene.getObjectByName(name).children[0];
    original.geometry.computeBoundingBox();const pos=original.geometry.boundingBox.getCenter(new T.Vector3());
    original.localToWorld(pos);head.worldToLocal(pos); original.visible=false;
    const pivot=new T.Group();head.add(pivot);pivot.position.copy(pos);eyeParts.push(pivot);
    oval(pivot,material(0xe5dbcb,0,.31),0,0,0,.188,.184,.186);
    oval(pivot,material(0x073b54,.31,.25),0,0,.172,.089,.090,.022);
    oval(pivot,new T.MeshStandardMaterial({color:0x10b5c9,emissive:0x048d9b,emissiveIntensity:.55,roughness:.21}),0,0,.182,.076,.077,.018);
    oval(pivot,pupil,0,0,.193,.032,.033,.012,16);
    oval(pivot,new T.MeshBasicMaterial({color:0xf2ffff}),-.022,.022,.207,.011,.011,.006,8);
  }
  // Tears for crying: a glowing drop runs down under each eye, one after the other.
  const tearMaterial=new T.MeshStandardMaterial({color:0xa8f6ff,emissive:0x29d3ff,emissiveIntensity:.9,
    metalness:0,roughness:.08,transparent:true,opacity:0,depthWrite:false});
  const tears=eyeParts.map(eye=>{
    // Just under the lower lid and in front of the cheek, so the skin never hides it.
    const x=eye.position.x*1.02,y=eye.position.y-.15,z=eye.position.z+.34;
    const drop=oval(head,tearMaterial.clone(),x,y,z,.032,.05,.026,12);
    drop.visible=false;drop.renderOrder=2;return {drop,x,y,z};
  });
  const weights=skin.morphTargetInfluences, ids=skin.morphTargetDictionary;
  function set(name,value){weights[ids[name]]=T.MathUtils.clamp(value,0,1);}
  function draw(p){
    const laugh=p.laugh||0,cry=p.cry||0,time=p.time||0;
    const bounce=laugh*Math.abs(Math.sin(time*13));
    const s=Math.max(p.smile,laugh),d=Math.max(p.sad,cry),a=p.anger;
    orient(neck,p.y*.29+d*.17+a*.09-bounce*.045,p.x*.65,p.roll+d*.046-s*.022+cry*.03*Math.sin(time*2.1));
    for(const eye of eyeParts)orient(eye,p.eyeY*.24+d*.09,p.eyeX*.33,0);
    weights.fill(0);set('browInnerUp',d*.98+s*.10);set('jawForward',a*.52);
    set('jawOpen',p.jaw*.78+s*.29+d*.074+laugh*.18+bounce*.3);
    set('mouthFunnel',p.roundness*.67);set('mouthPucker',p.roundness*.23+d*.14);
    set('mouthShrugLower',d*.76);set('mouthRollLower',a*.33);
    for(const side of ['L','R']){
      const sideSet=(key,v)=>set(key+'_'+side,v);
      sideSet('mouthSmile',s*(side==='L'?1:.92));sideSet('cheekSquint',s*.94+a*.12);
      sideSet('mouthDimple',s*.49);sideSet('mouthUpperUp',s*.39+a*.16);
      sideSet('eyeSquint',s*.45+a*.68+laugh*.35+cry*.4);sideSet('eyeBlink',p.blink+d*.12+cry*.18);
      sideSet('browDown',a*(side==='L'?1:.89)+d*.17);
      sideSet('noseSneer',a*.61);sideSet('mouthPress',a*.90);
      sideSet('mouthFrown',d*.98+a*.22);sideSet('browOuterUp',s*.17);
      sideSet('eyeWide',p.attention*.13);
    }
    tears.forEach((tear,i)=>{
      const fall=(time*.55+i*.5)%1;
      tear.drop.visible=cry>.05;
      tear.drop.material.opacity=Math.min(1,cry*1.4)*(1-fall*.7);
      tear.drop.position.set(tear.x+fall*.02*Math.sign(tear.x),tear.y-fall*.42,tear.z+fall*.05);
    });
    glow.value=.94+p.attention*.29+p.jaw*.13;
    renderer.render(scene3,camera);

  };
  let vertices = 0;
  scene3.traverse(obj => { if (obj.isMesh) vertices += obj.geometry.getAttribute("position").count; });
  return { draw, vertices, dispose(){
    observer.disconnect();
    scene3.traverse(obj=>{
      if(!obj.isMesh)return;
      obj.geometry.dispose();
      for(const mat of [].concat(obj.material))mat.dispose();
    });
    tearMaterial.dispose();display.dispose();environment.dispose();renderer.dispose();
  }};
}
