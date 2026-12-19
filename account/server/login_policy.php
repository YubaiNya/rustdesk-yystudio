<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\{DB,Schema};
return new class extends Migration {
    public function up(): void {
        foreach (['yy_accounts','yy_verified'] as $table) {
            if (!Schema::hasColumn($table,'login_method')) {
                Schema::table($table,function(Blueprint $t) {
                    $t->string('login_method',16)->default('totp');
                });
            }
        }
    }
    public function down(): void {
        DB::table('yy_verified')->where('login_method','password')->delete();
        DB::table('yy_accounts')->where('login_method','password')->update(['enabled'=>false]);
        foreach (['yy_verified','yy_accounts'] as $table) {
            Schema::table($table,fn(Blueprint $t)=>$t->dropColumn('login_method'));
        }
    }
};
