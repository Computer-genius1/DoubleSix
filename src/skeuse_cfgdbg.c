#include <dlfcn.h>
#include <stdlib.h>
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <pthread.h>
#include <mach/mach.h>
#include <mach/arm/thread_status.h>
typedef void* id; typedef void* SEL; typedef const void* CFTypeRef; typedef const void* CFAllocatorRef;
typedef void* Class; typedef void* Method; typedef void* IMP;
static IMP g_ccin, g_dictSet, g_arrIns, g_arrAdd, g_phInit;
static id (*msg)(id,SEL,...); static SEL (*sel)(const char*);
static CFTypeRef (*cfDataCreate)(CFAllocatorRef,const uint8_t*,long);
static CFTypeRef (*cfPLData)(CFAllocatorRef,CFTypeRef,unsigned long,unsigned long*,void*);
static void (*cfRelease)(CFTypeRef);
static long (*dyldslide)(unsigned); static long g_slide=-1;
#define LOGP "/var/mobile/Library/Logs/skeuse_cfg.log"
static int g_logs=0;
static void Lraw(const char*s){ if(g_logs>200) return; FILE*f=fopen(LOGP,"a"); if(f){ fputs(s,f); fclose(f); g_logs++; } }
/* uncapped logger for the launch probe so its lines are never dropped by the cap */
static void Lprobe(const char*s){ FILE*f=fopen(LOGP,"a"); if(f){ fputs(s,f); fclose(f);} }
static const char* u8(id s){ return s?(const char*)msg(s,sel("UTF8String")):"(nil)"; }
static void logslide(void){ if(g_slide<0 && dyldslide){ g_slide=dyldslide(0); char b[80]; snprintf(b,sizeof b,"SLIDE main=%#lx\n",(unsigned long)g_slide); Lraw(b);} }
/* --- exit/abort interpose: find why SpringBoard quits --- */
static void (*real_exit)(int); static void (*real__exit)(int); static void (*real_abort)(void);
static void logquit(const char*w,void*ra){ logslide(); char b[120]; snprintf(b,sizeof b,"QUIT %s ra=%p (unslid=%#lx)\n",w,ra,((unsigned long)ra-(g_slide<0?0:g_slide))); Lraw(b);
  FILE*f=fopen(LOGP,"a"); if(f)fclose(f); }
static void my_exit(int c){ logquit("exit",__builtin_return_address(0)); if(!real_exit)real_exit=dlsym(RTLD_NEXT,"exit"); real_exit(c); }
static void my__exit(int c){ logquit("_exit",__builtin_return_address(0)); if(!real__exit)real__exit=dlsym(RTLD_NEXT,"_exit"); real__exit(c); }
static void my_abort(void){ logquit("abort",__builtin_return_address(0)); if(!real_abort)real_abort=dlsym(RTLD_NEXT,"abort"); real_abort(); }
/* --- IOPMAssertion family: powerd is wedged on n61, so SpringBoard's launch-time
   IOPMAssertionCreateWithName does a sync mach_msg to powerd that never returns.
   Fake success (no RPC) so applicationDidFinishLaunching can proceed. Assertions are
   advisory (idle/display sleep hints); skipping them is harmless for bring-up. --- */
extern int IOPMAssertionCreateWithName(const void*,unsigned,const void*,unsigned*);
extern int IOPMAssertionCreateWithProperties(const void*,unsigned*);
extern int IOPMAssertionCreate(const void*,unsigned,unsigned*);
extern int IOPMAssertionRelease(unsigned);
static int g_pm=0;
static int my_pm_name(const void*t,unsigned l,const void*n,unsigned*aid){ if(aid)*aid=0xDEAD; if(g_pm++<4)Lprobe("PM: IOPMAssertionCreateWithName stubbed (skip wedged powerd)\n"); return 0; }
static int my_pm_props(const void*p,unsigned*aid){ if(aid)*aid=0xDEAD; if(g_pm++<4)Lprobe("PM: IOPMAssertionCreateWithProperties stubbed\n"); return 0; }
static int my_pm_create(const void*t,unsigned l,unsigned*aid){ if(aid)*aid=0xDEAD; if(g_pm++<4)Lprobe("PM: IOPMAssertionCreate stubbed\n"); return 0; }
static int my_pm_rel(unsigned aid){ return 0; }
__attribute__((used)) static struct{const void*r;const void*o;} _ip[] __attribute__((section("__DATA,__interpose"))) = {
  {(const void*)my_exit,(const void*)exit},{(const void*)my__exit,(const void*)_exit},{(const void*)my_abort,(const void*)abort},
  {(const void*)my_pm_name,(const void*)IOPMAssertionCreateWithName},
  {(const void*)my_pm_props,(const void*)IOPMAssertionCreateWithProperties},
  {(const void*)my_pm_create,(const void*)IOPMAssertionCreate},
  {(const void*)my_pm_rel,(const void*)IOPMAssertionRelease} };
static id my_ccin(id self, SEL cmd, id name){
  id r=((id(*)(id,SEL,id))g_ccin)(self,cmd,name); const char*nm=u8(name);
  if(r){ char b[200]; snprintf(b,sizeof b,"ccin:%s orig OK\n",nm); Lraw(b); return r; }
  char path[600]; snprintf(path,sizeof path,"/System/Library/CoreServices/SpringBoard.app/%s.plist",nm);
  int fd=open(path,O_RDONLY); if(fd<0){ return r; }
  static uint8_t buf[131072]; long len=0,k; while(len<(long)sizeof(buf)&&(k=read(fd,buf+len,sizeof(buf)-len))>0)len+=k; close(fd);
  CFTypeRef d=cfDataCreate(NULL,buf,len); CFTypeRef pl=cfPLData(NULL,d,0,NULL,NULL); cfRelease(d);
  { char b[200]; snprintf(b,sizeof b,"ccin:%s manual %s\n",nm,pl?"OK":"nil"); Lraw(b); }
  return (id)pl;
}
static const char* keyname(id key){ if(!key) return "(nilkey)"; id ks=msg(key,sel("description")); return ks?u8(ks):"?"; }
static int ndict=0;
static void my_dictSet(id self, SEL cmd, id val, id key){
  if(!val){ if(ndict++<8){ char b[240]; snprintf(b,sizeof b,"NILSKIP dict key=%s\n",keyname(key)); Lraw(b);} return; }
  ((void(*)(id,SEL,id,id))g_dictSet)(self,cmd,val,key);
}
static void my_arrIns(id self, SEL cmd, id obj, unsigned long idx){ if(!obj) return; ((void(*)(id,SEL,id,unsigned long))g_arrIns)(self,cmd,obj,idx); }
static void my_arrAdd(id self, SEL cmd, id obj){ if(!obj) return; ((void(*)(id,SEL,id))g_arrAdd)(self,cmd,obj); }
static void symlog(const char*tag, uintptr_t a){
  Dl_info di; char b[256];
  if(a && dladdr((void*)a,&di)){
    const char*fn=di.dli_fname?di.dli_fname:"?"; const char*bn=fn;
    for(const char*p=fn;*p;p++) if(*p=='/') bn=p+1;
    if(di.dli_sname)
      snprintf(b,sizeof b,"WD %s %p %s`%s+%#lx (img+%#lx)\n",tag,(void*)a,bn,di.dli_sname,
               (unsigned long)(a-(uintptr_t)di.dli_saddr),(unsigned long)(a-(uintptr_t)di.dli_fbase));
    else
      snprintf(b,sizeof b,"WD %s %p %s`img+%#lx\n",tag,(void*)a,bn,(unsigned long)(a-(uintptr_t)di.dli_fbase));
  } else snprintf(b,sizeof b,"WD %s %p (no dladdr)\n",tag,(void*)a);
  Lprobe(b);
}
/* walk the CURRENT thread's frames (r7 chain) and dladdr each return address */
static void bt_here(const char*tag){
  uintptr_t fp=(uintptr_t)__builtin_frame_address(0); uintptr_t sp=(uintptr_t)&fp;
  for(int i=0;i<24 && fp && fp>sp && !(fp&3);i++){
    uintptr_t next=((uintptr_t*)fp)[0], ret=((uintptr_t*)fp)[1];
    symlog(tag,ret);
    if(next<=fp) break;
    fp=next;
  }
}
/* --- IMMUTABLE-dict guard: +[NSDictionary dictionaryWith...]/@{} go through
   -[__NSPlaceholderDictionary initWithObjects:forKeys:count:], which throws
   "insert nil object" if any objects[i] is nil (fix9 only guarded the MUTABLE
   __NSCFDictionary path). On n61 the localized device name comes back nil.
   Log the nil key + caller backtrace (pins the crash site), then drop the nil
   pair so the immutable dict is built instead of aborting SpringBoard. --- */
static int g_imm=0;
static id my_phInit(id self, SEL cmd, id* objs, id* keys, unsigned long cnt){
  int hasnil=0; for(unsigned long i=0;i<cnt;i++) if(!objs[i]){ hasnil=1; break; }
  if(!hasnil) return ((id(*)(id,SEL,id*,id*,unsigned long))g_phInit)(self,cmd,objs,keys,cnt);
  if(g_imm++<8){
    for(unsigned long i=0;i<cnt;i++) if(!objs[i]){ char b[240]; snprintf(b,sizeof b,"IMMNIL idx=%lu/%lu key=%s\n",i,cnt,keyname(keys?keys[i]:0)); Lprobe(b); }
    bt_here("imm");
  }
  /* shortcut: 128-pair cap on the filtered copy; config dicts are tiny. Upgrade to malloc if a >128-entry dict ever hits this. */
  id fo[128], fk[128]; unsigned long n=0;
  for(unsigned long i=0;i<cnt && n<128;i++) if(objs[i]){ fo[n]=objs[i]; fk[n]=keys?keys[i]:0; n++; }
  return ((id(*)(id,SEL,id*,id*,unsigned long))g_phInit)(self,cmd,fo,fk,n);
}
/* --- WATCHDOG: dump the stuck main thread's stack if ADFL never returns --- */
static thread_act_t g_main;
static volatile int g_adfl_done=0;
static void dump_main_stack(void){
  if(thread_suspend(g_main)!=KERN_SUCCESS){ Lprobe("WD suspend FAIL\n"); return; }
  arm_thread_state_t st; mach_msg_type_number_t cnt=ARM_THREAD_STATE_COUNT;
  if(thread_get_state(g_main,ARM_THREAD_STATE,(thread_state_t)&st,&cnt)==KERN_SUCCESS){
    uintptr_t pc=st.__pc, lr=st.__lr, fp=st.__r[7], sp=st.__sp;
    char hb[176]; snprintf(hb,sizeof hb,"WD main stuck: pc=%p lr=%p r7=%p sp=%p\n",(void*)pc,(void*)lr,(void*)fp,(void*)sp); Lprobe(hb);
    symlog("pc",pc); symlog("lr",lr);
    for(int i=0;i<48 && fp && fp>sp && !(fp&3);i++){
      uintptr_t next=((uintptr_t*)fp)[0], ret=((uintptr_t*)fp)[1];
      symlog("ra",ret);
      if(next<=fp) break;
      fp=next;
    }
  } else Lprobe("WD get_state FAIL\n");
  thread_resume(g_main);
  Lprobe("WD done\n");
}
static void* watchdog(void*arg){ (void)arg;
  for(int s=0;s<240 && !g_adfl_done;s++) sleep(1);
  if(!g_adfl_done){ Lprobe("WD: ADFL not done after 240s -- dumping stuck main stack\n"); dump_main_stack(); }
  return 0;
}
/* --- LAUNCH PROBE: does SpringBoard finish applicationDidFinishLaunching:? --- */
static IMP g_adfl;
static void my_adfl(id self, SEL cmd, id app){
  Lprobe("PROBE ADFL enter\n");
  pthread_t t; if(pthread_create(&t,0,watchdog,0)==0) pthread_detach(t);
  ((void(*)(id,SEL,id))g_adfl)(self,cmd,app);
  g_adfl_done=1;
  Lprobe("PROBE ADFL exit\n");
}
static Class (*gc)(const char*); static Method (*cgim)(Class,SEL); static IMP (*mgi)(Method); static IMP (*msi)(Method,IMP);
static void guard(const char*cls,const char*selname,IMP ni,IMP*o){ Class c=gc(cls); Method m=c?cgim(c,sel(selname)):0; if(m){ *o=mgi(m); msi(m,ni);} }
__attribute__((constructor)) static void init(void){
  g_main=pthread_mach_thread_np(pthread_self());   /* constructor runs on the main thread */
  void* o=dlopen("/usr/lib/libobjc.A.dylib",RTLD_NOW); if(!o)o=RTLD_DEFAULT;
  sel=(SEL(*)(const char*))dlsym(o,"sel_registerName"); msg=(id(*)(id,SEL,...))dlsym(o,"objc_msgSend");
  gc=(Class(*)(const char*))dlsym(o,"objc_getClass"); cgim=(Method(*)(Class,SEL))dlsym(o,"class_getInstanceMethod");
  mgi=(IMP(*)(Method))dlsym(o,"method_getImplementation"); msi=(IMP(*)(Method,IMP))dlsym(o,"method_setImplementation");
  dyldslide=(long(*)(unsigned))dlsym(RTLD_DEFAULT,"_dyld_get_image_vmaddr_slide");
  void* cf=dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",RTLD_NOW); if(!cf)cf=RTLD_DEFAULT;
  cfDataCreate=(CFTypeRef(*)(CFAllocatorRef,const uint8_t*,long))dlsym(cf,"CFDataCreate");
  cfPLData=(CFTypeRef(*)(CFAllocatorRef,CFTypeRef,unsigned long,unsigned long*,void*))dlsym(cf,"CFPropertyListCreateWithData");
  cfRelease=(void(*)(CFTypeRef))dlsym(cf,"CFRelease");
  guard("SBPlatformController","_copyConfigInfoWithName:",(IMP)my_ccin,&g_ccin);
  guard("__NSCFDictionary","setObject:forKey:",(IMP)my_dictSet,&g_dictSet);
  guard("__NSArrayM","insertObject:atIndex:",(IMP)my_arrIns,&g_arrIns);
  guard("__NSArrayM","addObject:",(IMP)my_arrAdd,&g_arrAdd);
  guard("__NSPlaceholderDictionary","initWithObjects:forKeys:count:",(IMP)my_phInit,&g_phInit);
  guard("SpringBoard","applicationDidFinishLaunching:",(IMP)my_adfl,&g_adfl);
  { char b[96]; snprintf(b,sizeof b,"=== cfg FIX10 (fix9 + immutable-dict nil guard=%s) injected ===\n", g_phInit?"hooked":"NOHOOK"); Lprobe(b); }
}
