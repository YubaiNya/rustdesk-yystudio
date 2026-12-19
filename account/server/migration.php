<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;
return new class extends Migration {
 public function up(): void {
    if (!Schema::hasTable('yy_accounts')) Schema::create('yy_accounts',function(Blueprint $t){
        $t->foreignId('user_id')->primary()->constrained('users')->cascadeOnDelete();
        $t->unsignedBigInteger('credential_version');
        $t->boolean('enabled')->default(false);
    });
    if (!Schema::hasTable('yy_verified')) Schema::create('yy_verified',function(Blueprint $t){
        $t->foreignId('session_id')->primary()->constrained('auth_tokens')->cascadeOnDelete();
        $t->foreignId('user_id')->constrained('users')->cascadeOnDelete();
    });
    if (!Schema::hasTable('yy_devices')) Schema::create('yy_devices',function(Blueprint $t){
        $t->string('rdid',16)->primary();
        $t->foreignId('session_id')->unique()->constrained('auth_tokens')->cascadeOnDelete();
        $t->foreignId('user_id')->constrained('users')->cascadeOnDelete();
        $t->string('device_key',44);
        $t->string('handle',64)->unique();
        $t->unsignedBigInteger('auto_peer')->nullable();
        $t->boolean('receiving')->default(false);
        $t->unsignedBigInteger('seen');
    });
    if (!Schema::hasTable('yy_tickets')) Schema::create('yy_tickets',function(Blueprint $t){
        $t->string('digest',64)->primary();
        $t->string('nonce_hash',64);
        $t->unsignedBigInteger('caller');
        $t->unsignedBigInteger('target');
        $t->unsignedBigInteger('expires_at')->index();
    });
 }
 public function down(): void {
    foreach(['yy_tickets','yy_devices','yy_verified','yy_accounts'] as $name) Schema::dropIfExists($name);
 }
};
