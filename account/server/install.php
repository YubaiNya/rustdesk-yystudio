<?php
// Assemble an overlay against the exact deployed upstream sources. No production files as input.
[$self,$out,$src]=$argv;
function putFile($file,$contents){
    global $out;
    if(!is_dir(dirname("$out/$file")))mkdir(dirname("$out/$file"),0755,true);
    if(file_put_contents("$out/$file",$contents)===false)throw new Exception("Write error: ".$file);
}
function addAt($file,$needle,$replacement){
    global $out;
    $raw=file_get_contents("$out/$file");
    if(substr_count($raw,$needle)!==1)throw new Exception("Unrecognised source: ".$file);
    putFile($file,str_replace($needle,$replacement,$raw));
}
putFile('app/Http/Controllers/YYAccount.php',file_get_contents("$src/YYAccount.php"));
putFile('database/migrations/2026_12_19_000001_add_yy_devices.php',file_get_contents("$src/migration.php"));
putFile('database/migrations/2026_12_19_000002_yy_login_policy.php',file_get_contents("$src/login_policy.php"));
putFile('resources/views/me/yy-remote.blade.php',file_get_contents("$src/yy-remote.blade.php"));
$mark='$token = $this->issueToken($user, $request);';
addAt('app/Http/Controllers/Api/LoginController.php',$mark,$mark. <<<'END'

        \App\Http\Controllers\YYAccount::verified($user,$token,$method);
END);
$mark="Route::middleware('rustauth')->group(function (): void {";
addAt('routes/api.php',$mark,<<<'END'
Route::post('/yy/v1/redeem', [\App\Http\Controllers\YYAccount::class,'redeem'])->middleware('throttle:40,1,yy-redeem:');
Route::middleware('rustauth')->group(function (): void {
    Route::post('/yy/v1/enroll', [\App\Http\Controllers\YYAccount::class,'enroll'])->middleware('throttle:30,1,yy-enroll:');
    Route::post('/yy/v1/issue', [\App\Http\Controllers\YYAccount::class,'issue'])->middleware('throttle:30,1,yy-issue:');
END);
$mark="Route::middleware(['auth', 'me.account'])->prefix('me')->name('me.')->group(function () {";
addAt('routes/web.php',$mark,$mark. <<<'END'

    Route::get('/remote',[\App\Http\Controllers\YYAccount::class,'show'])->name('yy.show');
    Route::post('/remote',[\App\Http\Controllers\YYAccount::class,'policy'])->middleware('throttle:6,1,yy-policy:')->name('yy.policy');
END);
$mark="@include('admin.partials.flash')";
addAt('resources/views/me/profile/index.blade.php',$mark,$mark. <<<'END'

    <p><a class="rd-btn rd-btn--primary" href="{{ route('me.yy.show') }}">我的设备与同账号远控</a></p>
END);
