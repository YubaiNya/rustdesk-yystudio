<?php
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use App\Models\{User,AddressBook,AuthToken};
use App\Services\TwoFactorService;
require 'vendor/autoload.php';
$app=require 'bootstrap/app.php';
$kernel=$app->make(Illuminate\Contracts\Http\Kernel::class);
$kernel->bootstrap();
$app->make(Illuminate\Contracts\Debug\ExceptionHandler::class)->reportable(function(Throwable $e){echo 'test exception '.get_class($e).' '.basename($e->getFile()).':'.$e->getLine()."\n";});
function ok($v,$name){if(!$v){echo "FAIL $name\n";exit(1);}echo "PASS $name\n";}
ok(app()->environment('testing') && DB::connection()->getDatabaseName()==='yy_testing' && getenv('DB_HOST')==='127.0.0.1','isolated database');
ok(Illuminate\Support\Facades\Route::getRoutes()->match(Request::create('/api/yy/v1/enroll','POST'))->uri()==='api/yy/v1/enroll','enrollment route');
function sendreq($method,$path,$body,$token=null){
    global $kernel;
    $server=['HTTP_ACCEPT'=>'application/json','CONTENT_TYPE'=>'application/json','REMOTE_ADDR'=>'127.0.0.1'];
    if($token!==null)$server['HTTP_AUTHORIZATION']='Bearer '.$token;
    $req=Request::create('https://desk.yystudio.com.cn/api/'.$path,$method,[],[],[],$server,json_encode($body));
    $r=$kernel->handle($req);
    $kernel->terminate($req,$r);
    return [$r->getStatusCode(),json_decode($r->getContent(),true)];
}
function api($path,$body,$token=null){return sendreq('POST',$path,$body,$token);}
function device($account,$id,$mfa=true){
    global $auth,$keys;
    [$u,$p]=$auth[$account];
    $cred=['username'=>$u->username,'password'=>$p,'id'=>$id,'uuid'=>bin2hex(random_bytes(16)),'type'=>'account','deviceInfo'=>['os'=>'Windows','name'=>'Lab-'.$account,'type'=>'desktop']];
    if($mfa){
        $sec=app(TwoFactorService::class);
        // Each fixture simulates an independently provisioned authenticator clock tick.
        User::whereKey($u->id)->update(['two_factor_last_counter'=>null]);
        $cred['tfaCode']=$sec->currentCode($u->two_factor_secret);
    }
    [$rc,$a]=api('login',$cred);
    ok($rc===200 && isset($a['access_token']),'client login '.$account);
    $kp=$GLOBALS['testkey'][$id]??=sodium_crypto_sign_keypair();
    $pk=base64_encode(sodium_crypto_sign_publickey($kp));
    $keys[$id]=$pk;
    file_put_contents('/tmp/yy-peer-keys.json',json_encode($keys));
    return ['id'=>$id,'token'=>$a['access_token'],'pk'=>$pk,'sk'=>sodium_crypto_sign_secretkey($kp)];
}
function proof($op,$client,$other='',$nonce='',$ticket=''){
    $id=$client['id'];$time=(string)time();$pk=$client['pk'];
    $data=compact('id','other','nonce','time','pk');
    $subject=base64_encode(hash('sha256',$client['token'],true));
    if($op==='redeem'){
        $data['handle']=$client['handle']; $data['ticket']=$ticket;
        $subject=$client['handle'].':'.base64_encode(hash('sha256',$ticket,true));
    }
    $data['signature']=base64_encode(sodium_crypto_sign_detached(implode("\n",['YYStudio/1',$op,$id,$other,$nonce,$time,$subject]),$client['sk']));
    return $data;
}
function registerDevice(&$client,$expected=true){
    [$rc,$res]=api('yy/v1/enroll',proof('enroll',$client),$client['token']);
    if($rc!==200)echo "HTTP $rc ".(isset($res['error'])?'error':'unknown')."\n";
    ok($rc===200 && isset($res['revision']) && (strlen($res['handle'])===64)===$expected,'enroll & account policy');
    $client['handle']=$res['handle'];
}
function issue($caller,$host,$nonce) {
    return api('yy/v1/issue',proof('issue',$caller,$host['id'],$nonce),$caller['token']);
}
function useTicket($c,$host,$nonce,$ticket) {
    return api('yy/v1/redeem',proof('redeem',$host,$c['id'],$nonce,$ticket));
}
$auth=[];$keys=[];
foreach(['alice','bob','plain'] as $label){
    $mfa=$label!=='plain'; $p=bin2hex(random_bytes(19));
    $u=User::create(['username'=>$label.bin2hex(random_bytes(4)),'password'=>$p,'is_admin'=>false,'login_verify'=>$mfa?'totp':'off','status'=>1,'two_factor_enabled'=>$mfa,'two_factor_secret'=>$mfa?app(TwoFactorService::class)->generateSecret():null,'two_factor_confirmed_at'=>$mfa?now():null]);
    $auth[$label]=[$u,$p];
    if($mfa)DB::table('yy_accounts')->insert(['user_id'=>$u->id,'credential_version'=>max(1,(int)$u->fresh()->credential_version),'enabled'=>true]);
}
$seed=random_int(100000000,899999999);
$plain=device('plain',(string)$seed++,false);
$a=device('alice',(string)$seed++);$b=device('alice',(string)$seed++);$x=device('bob',(string)$seed++);
registerDevice($plain,false);registerDevice($a);registerDevice($b);registerDevice($x);registerDevice($b);
[$rc,$book]=api('ab/personal',[],$a['token']);
[$rc,$peers]=api('ab/peers?ab='.$book['guid'],[],$a['token']);
ok($rc===200 && $peers['total']===2 && in_array($b['id'],array_column($peers['data'],'id')) && !array_filter(array_column($peers['data'],'hash')),'two-session list, no duplicate and no passwords');
$bad=proof('enroll',$a); $bad['pk']=$x['pk'];
ok(api('yy/v1/enroll',$bad,$a['token'])[0]===403,'unrelated device proof rejected');
$nonce=base64_encode(random_bytes(32));
ok(issue($x,$b,$nonce)[0]===403,'cross-account rejected');
ok(issue($plain,$b,$nonce)[0]===403,'no TOTP rejected');
[$rc,$r]=issue($a,$b,$nonce);
ok($rc===200 && isset($r['ticket']),'grant issued');
ok(useTicket($a,$b,base64_encode(random_bytes(32)),$r['ticket'])[0]===403,'wrong challenge rejected');
ok(useTicket($a,$b,$nonce,$r['ticket'])[1]['allowed']===true,'same account authenticated');
ok(useTicket($a,$b,$nonce,$r['ticket'])[0]===403,'replay rejected');
$nonce=base64_encode(random_bytes(32));$t=issue($a,$b,$nonce)[1]['ticket'];
DB::table('yy_tickets')->update(['expires_at'=>time()-1]);
ok(useTicket($a,$b,$nonce,$t)[0]===403,'expired grant rejected');
$t=issue($a,$b,$nonce)[1]['ticket'];
DB::table('yy_accounts')->where('user_id',$auth['alice'][0]->id)->update(['enabled'=>false]);
ok(useTicket($a,$b,$nonce,$t)[0]===403,'account permission revoked');
DB::table('yy_accounts')->where('user_id',$auth['alice'][0]->id)->update(['enabled'=>true]);
$t=issue($a,$b,$nonce)[1]['ticket'];
api('logout',[],$b['token']);
ok(useTicket($a,$b,$nonce,$t)[0]===403 && issue($a,$b,$nonce)[0]===403,'target logout rejected');
api('logout',[],$a['token']);
ok(issue($a,$b,$nonce)[0]===401,'caller logout rejected');
$user=$auth['alice'][0]->fresh();
$controller=app(App\Http\Controllers\YYAccount::class);
$web=function($body=[])use($user){
 $req=Request::create('https://desk.yystudio.com.cn/me/remote','POST',$body);
 $req->setUserResolver(fn()=>$user);$req->setLaravelSession(app('session')->driver());return $req;
};
$service=app(TwoFactorService::class);
$controller->policy($web(['action'=>'disable']),$service);
ok(!DB::table('yy_verified')->where('user_id',$user->id)->exists(),'disable invalidates existing MFA grants');
$legacy=device('alice',(string)$seed++);registerDevice($legacy,false);
$controller->policy($web(['action'=>'enable','code'=>'not-a-code']),$service);
ok(!DB::table('yy_accounts')->where('user_id',$user->id)->value('enabled'),'invalid authenticator cannot enable');
User::whereKey($user->id)->update(['two_factor_last_counter'=>null]);
$controller->policy($web(['action'=>'enable','code'=>$service->currentCode($user->two_factor_secret)]),$service);
ok((bool)DB::table('yy_accounts')->where('user_id',$user->id)->value('enabled'),'own verified enrollment');
$c=device('alice',(string)$seed++);registerDevice($c);
$d=device('alice',(string)$seed++);registerDevice($d);
$nonce=base64_encode(random_bytes(32));
[$rc,$out]=issue($c,$d,$nonce);
ok($rc===200,'fresh TOTP sessions after opt-in');
registerDevice($legacy,false);
ok(issue($legacy,$d,$nonce)[0]===403 && issue($d,$legacy,$nonce)[0]===403,'both directions require fresh MFA login');
ok(issue($d,$d,$nonce)[0]===403,'loopback rejected');
$proof=proof('issue',$c,$d['id'],$nonce); $proof['other']=$a['id'];
ok(api('yy/v1/issue',$proof,$c['token'])[0]===403,'modified recipient rejected');
$k=$keys[$d['id']];$keys[$d['id']]=$c['pk'];
file_put_contents('/tmp/yy-peer-keys.json',json_encode($keys));
ok(issue($c,$d,$nonce)[0]===403,'rotated host identity rejected');
$keys[$d['id']]=$k;file_put_contents('/tmp/yy-peer-keys.json',json_encode($keys));
$controller->policy($web(['action'=>'remove','device'=>$c['id']]),$service);
$first=useTicket($c,$d,$nonce,$out['ticket'])[0];
$second=issue($c,$d,$nonce)[0];
echo "Revocation statuses $first $second\n";
ok($first===403 && $second===401,'unbind revokes caller and outstanding ticket');
ok(!AddressBook::personalFor($user)->peers()->where('rustdesk_id',$c['id'])->exists(),'unbind removes automatic entry');
ok($controller->show($web())->name()==='me.yy-remote','self service page');
$new=device('bob',$d['id']);
registerDevice($new);
ok(api('ab/personal',[],$d['token'])[0]===401,'switching accounts invalidates previous enrollment session');
ok(!AddressBook::personalFor($user)->peers()->where('rustdesk_id',$d['id'])->exists(),'switch removes stale automatic peer');
echo "Isolated test complete\n";
