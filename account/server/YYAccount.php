<?php
namespace App\Http\Controllers;
use App\Models\{User,AuthToken,AddressBook,AddressBookPeer,LoginLog};
use App\Services\TwoFactorService;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
final class YYAccount {
    private static function check(bool $ok): void {
        abort_unless($ok,403,'Device authorization unavailable');
    }
    private static function passwordEligible(User $u): bool {
        return $u->isActive() && !$u->is_admin && !$u->is_protected_admin && !$u->force_sso
            && !$u->two_factor_enabled && $u->login_verify === User::LOGIN_VERIFY_OFF
            && !$u->adminRoles()->exists();
    }
    private static function activeMethod(User $u): ?string {
        if (!$u->isActive()) return null;
        $method=DB::table('yy_accounts')->where('user_id',$u->id)
            ->where('credential_version',max(1,(int)$u->credential_version))
            ->where('enabled',true)->value('login_method');
        if ($method===LoginLog::METHOD_TOTP && $u->hasActiveTotp()) return $method;
        if ($method===LoginLog::METHOD_PASSWORD && self::passwordEligible($u)) return $method;
        return null;
    }
    public static function verified(User $u,AuthToken $t,string $method): void {
        if (!in_array($method,[LoginLog::METHOD_TOTP,LoginLog::METHOD_PASSWORD],true)) return;
        if ($u->id!=$t->user_id || self::activeMethod($u)!==$method) return;
        DB::table('yy_verified')->insert(['user_id'=>$u->id,'session_id'=>$t->id,'login_method'=>$method]);
    }
    // Console-only provisioning. The live host must already have signed a registration
    // for the explicitly selected login. Other pre-existing sessions remain untrusted.
    public static function enablePasswordForHost(User $account,AuthToken $host,string $publicKey): void {
        self::check(app()->runningInConsole());
        DB::transaction(function() use($account,$host,$publicKey) {
            $u=User::lockForUpdate()->findOrFail($account->id);
            $t=AuthToken::lockForUpdate()->findOrFail($host->id);
            $d=DB::table('yy_devices')->where('session_id',$t->id)->where('user_id',$u->id)
                ->where('receiving',true)->lockForUpdate()->first();
            self::check(self::passwordEligible($u) && $d && $t->user_id==$u->id
                && $t->status===AuthToken::STATUS_ACTIVE && $t->expires_at?->isFuture()
                && $t->credential_version===max(1,(int)$u->credential_version)
                && $d->rdid===(string)$t->rustdesk_id && abs(time()-$d->seen)<=150
                && hash_equals($d->device_key,$publicKey)
                && hash_equals(self::registry()[$d->rdid]??'',$publicKey));
            self::check(LoginLog::where('user_id',$u->id)->where('auth_token_id',$t->id)
                ->where('status',LoginLog::STATUS_SUCCESS)->where('method',LoginLog::METHOD_PASSWORD)->exists());
            DB::table('yy_accounts')->updateOrInsert(['user_id'=>$u->id],[
                'enabled'=>true,'login_method'=>LoginLog::METHOD_PASSWORD,
                'credential_version'=>max(1,(int)$u->credential_version)]);
            DB::table('yy_verified')->where('user_id',$u->id)->delete();
            self::verified($u,$t,LoginLog::METHOD_PASSWORD);
            self::check(self::verifiedToken($u,$t));
        },3);
    }
    private static function verifiedToken(User $u,AuthToken $t): bool {
        $method=self::activeMethod($u);
        return $method!==null && $t->user_id==$u->id && $t->status===AuthToken::STATUS_ACTIVE && $t->expires_at?->isFuture()
            && $t->credential_version===max(1,(int)$u->credential_version)
            && DB::table('yy_verified')->where('session_id',$t->id)->where('user_id',$u->id)->where('login_method',$method)->exists();
    }
    private static function digest(string $s): string {return base64_encode(hash('sha256',$s,true));}
    private static function decode($s,int $n): string {
        self::check(is_string($s) && strlen($s)<128);
        $b=base64_decode($s,true);
        self::check(is_string($b) && strlen($b)===$n && base64_encode($b)===$s);
        return $b;
    }
    private static function identity(Request $r,string $role): array {
        $fields=$r->only(['id','other','time','nonce','signature','pk']);
        if($role==='enroll') {
            $fields['other']=$fields['other']??'';
            $fields['nonce']=$fields['nonce']??'';
        }
        self::check(count($fields)===6 && count(array_filter($fields,'is_string'))===6);
        $id=$fields['id'];$other=$fields['other'];$nonce=$fields['nonce'];$time=$fields['time'];
        self::check(preg_match('/\A[0-9]{6,16}\z/',$id)===1 && ctype_digit($time) && strlen($time)===10 && abs((int)$time-time())<=60);
        if($role==='enroll') self::check($other==='' && $nonce==='');
        else {
            self::check(preg_match('/\A[0-9]{6,16}\z/',$other)===1 && $other!==$id);
            self::decode($nonce,32);
        }
        if($role!=='redeem'){
            $token=$r->attributes->get('auth_token');
            self::check($token instanceof AuthToken && (string)$token->rustdesk_id===$id);
            $subject=self::digest((string)$r->bearerToken());
        } else {
            $handle=$r->input('handle');
            self::check(is_string($handle) && preg_match('/\A[a-f0-9]{64}\z/',$handle)===1);
            self::decode($r->input('ticket'),32);
            $subject=$handle.':'.self::digest($r->input('ticket'));
        }
        $message=implode("\n",['YYStudio/1',$role,$id,$other,$nonce,$time,$subject]);
        self::check(sodium_crypto_sign_verify_detached(self::decode($fields['signature'],64),$message,self::decode($fields['pk'],32)));
        return $fields;
    }
    private static function registry(): array {
        $p=app()->environment('testing')?'/tmp/yy-peer-keys.json':'/run/yy-public/peers.json';
        abort_unless(is_readable($p) && abs(time()-filemtime($p))<=90,503);
        return json_decode(file_get_contents($p),true,32,JSON_THROW_ON_ERROR);
    }
    public function enroll(Request $r) {
        $a=self::identity($r,'enroll');
        $t=$r->attributes->get('auth_token');
        $id=$a['id'];$pk=$a['pk'];
        $registered=self::registry()[$id]??null;
        $receiving=$registered!==null && hash_equals($registered,$pk);
        $platform=mb_substr((string)$t->device_os,0,40);
        $mobile=preg_match('/^(android|ios|iphone|ipad)/i',$platform)===1;
        self::check($receiving || ($mobile && $registered===null));
        return DB::transaction(function()use($t,$a,$id,$pk,$platform,$receiving){
            $u=User::lockForUpdate()->findOrFail($t->user_id);
            $t=AuthToken::lockForUpdate()->findOrFail($t->id);
            self::check($t->status===AuthToken::STATUS_ACTIVE && $u->isActive());
            $prior=DB::table('yy_devices')->where('rdid',$id)->lockForUpdate()->first();
            $handle=bin2hex(random_bytes(32));
            $peer=null;
            if($prior){
                self::check($t->id>=$prior->session_id && hash_equals($prior->device_key,$pk));
                if($t->id==$prior->session_id) {
                    $handle=$prior->handle;
                } else {
                    // An old signed-in copy must not re-enroll after the current device is unbound.
                    AuthToken::whereKey($prior->session_id)->where('user_id',$prior->user_id)
                        ->update(['status'=>AuthToken::STATUS_REVOKED]);
                    DB::table('yy_verified')->where('session_id',$prior->session_id)->delete();
                }
                if($prior->user_id==$u->id) $peer=$prior->auto_peer;
                elseif($prior->auto_peer) {
                    AddressBookPeer::whereKey($prior->auto_peer)->where('user_id',$prior->user_id)->where('rustdesk_id',$id)->delete();
                }
            }
            $book=AddressBook::personalFor($u);
            if($receiving && (!$prior || $prior->session_id!=$t->id || !$prior->receiving)
                && !AddressBookPeer::existsInBook($book->id,$id) && !$book->isFull()){
                $name=mb_substr((string)$t->device_name,0,80);
                $alias=str_starts_with(strtolower($platform),'win') && !$book->peers()->exists() ? '我的电脑' : ($name?:$platform);
                $peer=AddressBookPeer::create(['address_book_id'=>$book->id,'user_id'=>$u->id,'rustdesk_id'=>$id,
                    'alias'=>$alias,'platform'=>$platform,'tags'=>[]])->id;
            }
            DB::table('yy_devices')->updateOrInsert(['rdid'=>$id],['session_id'=>$t->id,'user_id'=>$u->id,
                'device_key'=>$pk,'auto_peer'=>$peer,'seen'=>time(),'receiving'=>$receiving,'handle'=>$handle]);
            $eligible=$receiving && self::verifiedToken($u,$t);
            $revision=hash('sha256',json_encode($book->peers()->orderBy('id')->get(['id','updated_at','alias','tags','note'])));
            return response()->json(['handle'=>$eligible?$handle:'','revision'=>$revision])->header('Cache-Control','no-store');
        },3);
    }
    private static function pair($caller,$target): array {
        $devices=DB::table('yy_devices')->whereIn('rdid',[$caller,$target])->orderBy('rdid')->lockForUpdate()->get()->keyBy('rdid');
        $c=$devices->get($caller);$h=$devices->get($target);
        self::check($c && $h && $c->user_id==$h->user_id && $h->receiving && $c->session_id!=$h->session_id);
        $u=User::lockForUpdate()->findOrFail($c->user_id);
        $registry=self::registry();
        foreach([$c,$h] as $d){
            $auth=AuthToken::lockForUpdate()->find($d->session_id);
            self::check($auth && (string)$auth->rustdesk_id===$d->rdid && self::verifiedToken($u,$auth));
            if($d->receiving || isset($registry[$d->rdid]))self::check(hash_equals($d->device_key,$registry[$d->rdid]??''));
        }
        return [$c,$h];
    }
    public function issue(Request $r){
        $a=self::identity($r,'issue');
        return DB::transaction(function()use($a,$r){
            [$c,$h]=self::pair($a['id'],$a['other']);
            self::check($c->session_id==$r->attributes->get('auth_token')->id && hash_equals($c->device_key,$a['pk']));
            $ticket=base64_encode(random_bytes(32));
            DB::table('yy_tickets')->where('expires_at','<=',time())->delete();
            DB::table('yy_tickets')->insert(['digest'=>hash('sha256',$ticket),'nonce_hash'=>hash('sha256',$a['nonce']),
                'caller'=>$c->session_id,'target'=>$h->session_id,'expires_at'=>time()+15]);
            return response()->json(['ticket'=>$ticket])->header('Cache-Control','no-store');
        },3);
    }
    public function redeem(Request $r){
        $a=self::identity($r,'redeem');
        return DB::transaction(function()use($a,$r){
            [$c,$h]=self::pair($a['other'],$a['id']);
            self::check(hash_equals($h->handle,$r->input('handle')) && hash_equals($h->device_key,$a['pk']));
            $consumed=DB::table('yy_tickets')->where('digest',hash('sha256',$r->input('ticket')))
                ->where('caller',$c->session_id)->where('target',$h->session_id)
                ->where('nonce_hash',hash('sha256',$a['nonce']))->where('expires_at','>',time())->delete();
            self::check($consumed===1);
            return response()->json(['allowed'=>true])->header('Cache-Control','no-store');
        },3);
    }
    public function show(Request $r){
        $u=$r->user();
        $devices=DB::table('yy_devices')->where('user_id',$u->id)->orderByDesc('seen')->get();
        $method=self::activeMethod($u);
        return view('me.yy-remote',['enabled'=>$method!==null,'passwordAccess'=>$method===LoginLog::METHOD_PASSWORD,'totp'=>$u->hasActiveTotp(),'devices'=>$devices]);
    }
    public function policy(Request $r,TwoFactorService $mfa){
        $u=$r->user();
        if($r->input('action')==='remove'){
            $device=DB::table('yy_devices')->where('user_id',$u->id)->where('rdid',(string)$r->input('device'))->first();
            abort_unless($device,404);
            DB::transaction(function()use($u,$device){
                AuthToken::whereKey($device->session_id)->where('user_id',$u->id)->update(['status'=>AuthToken::STATUS_REVOKED]);
                DB::table('yy_devices')->where('session_id',$device->session_id)->where('user_id',$u->id)->delete();
                if($device->auto_peer)AddressBookPeer::whereKey($device->auto_peer)->where('user_id',$u->id)->delete();
            });
            return back()->with('status','已解除绑定并撤销该设备的登录。');
        }
        $enabled=$r->input('action')==='enable';
        if($enabled && (!$u->hasActiveTotp() || !$mfa->verifyTotp($u,(string)$r->input('code')))){
            return back()->withErrors(['code'=>'请使用验证器中未使用过的新动态码。']);
        }
        DB::transaction(function()use($enabled,$u){
            DB::table('yy_accounts')->updateOrInsert(['user_id'=>$u->id],['enabled'=>$enabled,'login_method'=>LoginLog::METHOD_TOTP,'credential_version'=>max(1,(int)$u->credential_version)]);
            DB::table('yy_verified')->where('user_id',$u->id)->delete();
        });
        return back()->with('status',$enabled?'已开启。请在各设备用验证器重新登录。':'已关闭。后续连接需要原来的远控验证。');
    }
}
