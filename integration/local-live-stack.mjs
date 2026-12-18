/** Local synthetic AssetFlow stack for a live Copilot demo.
 * In-memory PGlite + AssetFlow Nest API; no real company records are used.
 */
import {PGlite} from '@electric-sql/pglite';
import {btree_gist} from '@electric-sql/pglite/contrib/btree_gist';
import {PGLiteSocketServer} from '@electric-sql/pglite-socket';
import {createRequire} from 'node:module';
import {readFileSync,readdirSync,existsSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomBytes} from 'node:crypto';

const serviceRoot=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const root=process.env.ASSETFLOW_ROOT || resolve(serviceRoot,'../assetflow');
const require=createRequire(resolve(root,'backend/package.json'));
const db=await PGlite.create({extensions:{btree_gist}});
const pgPort=Number(process.env.PGLITE_PORT||55432);
const apiPort=Number(process.env.ASSETFLOW_PORT||4000);
const server=new PGLiteSocketServer({db,host:'127.0.0.1',port:pgPort,maxConnections:20});
let app;
let closing=false;

try{
 for(const folder of readdirSync(resolve(root,'backend/prisma/migrations')).sort()){
  const p=resolve(root,'backend/prisma/migrations',folder,'migration.sql');
  if(existsSync(p))await db.exec(readFileSync(p,'utf8'));
 }
 await server.start();
 const dsn=`postgresql://postgres:postgres@127.0.0.1:${pgPort}/postgres`;
 Object.assign(process.env,{
  NODE_ENV:'test',
  DATABASE_URL:dsn,
  JWT_SECRET:randomBytes(32).toString('hex'),
  PORT:String(apiPort),
  CORS_ORIGINS:'http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174',
  BCRYPT_ROUNDS:'4',
  AUTH_THROTTLE_LIMIT:'1000',
  THROTTLE_LIMIT:'100000',
  REDIS_URL:'',
  MAIL_TRANSPORT:'dev',
  BOOTSTRAP_ADMIN_EMAIL:'',
  GOOGLE_CLIENT_ID:process.env.GOOGLE_CLIENT_ID || '385068047594-t9bs8ff0tsivqa5nevc6q21pbn6rgari.apps.googleusercontent.com',
  OTEL_SDK_DISABLED:'true',
 });
 const {NestFactory}=require('@nestjs/core');
 const {AppModule}=require(resolve(root,'backend/dist/app.module.js'));
 const {configureApp}=require(resolve(root,'backend/dist/configure-app.js'));
 app=await NestFactory.create(AppModule,{logger:['error','warn']});
 configureApp(app);
 await app.listen(apiPort,'127.0.0.1');
 const base=`http://127.0.0.1:${apiPort}/api`;
 const email='live.reviewer@assetflow.invalid';
 const holderEmail='live.holder@assetflow.invalid';
 const password='LiveDemo!2026';
 async function call(path,{method='GET',body,token}={}){
  const r=await fetch(base+path,{method,headers:{...(token?{Authorization:`Bearer ${token}`} : {}),'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
  const text=await r.text();
  let data={};try{data=text?JSON.parse(text):{};}catch{}
  if(!r.ok)throw Error(`API ${method} ${path} failed (${r.status}): ${typeof data.message==='string'?data.message:text.slice(0,200)}`);
  return data;
 }
 await call('/auth/signup',{method:'POST',body:{name:'Live Demo Reviewer',email,password}});
 await call('/auth/signup',{method:'POST',body:{name:'Live Demo Holder',email:holderEmail,password}});
 const {PrismaService}=require(resolve(root,'backend/dist/prisma/prisma.service.js'));
 const prisma=app.get(PrismaService);
 const finance=await prisma.department.create({data:{name:'Live Demo Finance'}});
 const operations=await prisma.department.create({data:{name:'Live Demo Operations'}});
 await db.query(`UPDATE "User" SET role='ADMIN', "departmentId"=$2 WHERE email=$1`,[email,finance.id]);
 await db.query(`UPDATE "User" SET "departmentId"=$2 WHERE email=$1`,[holderEmail,finance.id]);
 const reviewer=await prisma.user.findUnique({where:{email}});
 const holder=await prisma.user.findUnique({where:{email:holderEmail}});
 if(!reviewer||!holder)throw Error('Fixture users missing');
 const {token}=await call('/auth/login',{method:'POST',body:{email,password}});
 const category=await prisma.assetCategory.create({data:{name:'Live Demo Equipment'}});
 const asset=await prisma.asset.create({data:{
  name:'Synthetic live demo laptop',assetTag:'AF-LIVE-001',categoryId:category.id,
  serialNumber:'SYNTH-LIVE-0001',location:'Live Demo HQ',status:'ALLOCATED',condition:'GOOD'
 }});
 await prisma.allocation.create({data:{
  assetId:asset.id,departmentId:finance.id,holderUserId:holder.id,allocatedById:reviewer.id,status:'ACTIVE'
 }});
 await prisma.transferRequest.create({data:{
  assetId:asset.id,status:'APPROVED',requestedById:holder.id,toDepartmentId:operations.id,
  approvedById:reviewer.id,reason:'Synthetic approved transfer for the live demo',
  resolvedAt:new Date(Date.now()-86400000)
 }});
 const now=new Date();
 const cycle=await call('/audits',{method:'POST',token,body:{
  name:'Live demo audit - Q4 2026 synthetic',scopeDepartmentId:finance.id,jurisdiction:'IN-RJ',
  startDate:now.toISOString(),endDate:new Date(now.getTime()+7*86400000).toISOString()
 }});
 if(cycle.status!=='OPEN')throw Error('Fixture cycle is not open');
 await call(`/audits/${cycle.id}/auditors`,{method:'POST',token,body:{auditorIds:[reviewer.id]}});
 const items=await call(`/audits/${cycle.id}/items`,{token});
 const item=items.items?.find((entry)=>entry.assetId===asset.id);
 if(!item?.id)throw Error('Fixture audit item missing');
 await prisma.auditItem.update({where:{id:item.id},data:{
  result:'MISSING',notes:'Synthetic live demo: asset not physically observed at the assigned location.',
  auditedById:reviewer.id,auditedAt:new Date()
 }});
 console.log('READY '+JSON.stringify({
  apiBase:base,webUrl:'http://localhost:5173',email,holderEmail,password,
  cycleId:cycle.id,itemId:item.id,assetTag:asset.assetTag,synthetic:true
 }));
 const shutdown=async()=>{if(closing)return;closing=true;try{if(app)await app.close();}catch{}try{await server.stop();}catch{}try{await db.close();}catch{}process.exit(0);};
 process.on('SIGINT',shutdown);process.on('SIGTERM',shutdown);
 await new Promise(()=>{});
}catch(error){
 console.error('STACK_ERROR',error?.stack||error);
 try{if(app)await app.close();}catch{}
 try{await server.stop();}catch{}
 try{await db.close();}catch{}
 process.exit(1);
}
