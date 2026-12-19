@extends('layouts.me')
@section('title','我的设备与同账号远控')
@section('content')
@include('admin.partials.flash')
<header class="rd-page-header">
 <div><h1 class="rd-page-header__title">我的设备</h1>
 <p>定制版登录后会登记设备。可接收远控的设备会同时出现在个人地址簿中。</p></div>
</header>
<div class="rd-card">
 <div class="rd-card__body">
  <h2>同账号免密远控 · {{ $enabled ? '已开启' : '已关闭' }}</h2>
  <p>开启后，新登录的设备须通过验证器。任何通过验证并登录本账号的设备，都能控制本账号下已启用固定密码和密码验证的电脑。仅在自己的设备上使用。</p>
  <p>退出账号、解绑或关闭后，新的连接仍可使用原固定密码。已连接的会话请在被控端手动断开。</p>
  @if(!$totp)
    <a class="rd-btn rd-btn--primary" href="{{ route('me.two-factor.show') }}">先绑定验证器</a>
  @else
   <form method="post" action="{{ route('me.yy.policy') }}">
    @csrf
    @if($enabled)
     <button class="rd-btn" name="action" value="disable">关闭免密远控</button>
    @else
     <label class="rd-label" for="code">验证器中的新动态码</label>
     <input class="rd-input" id="code" name="code" inputmode="numeric" autocomplete="one-time-code" required pattern="[0-9]{6}" maxlength="6">
     <button class="rd-btn rd-btn--primary" name="action" value="enable">为本账号开启免密远控</button>
    @endif
   </form>
  @endif
 </div>
</div>
<div class="rd-card"><div class="rd-card__body">
<h2>已登记的设备</h2>
<p>解除绑定会撤销该设备的登录和自动创建的地址簿条目。若设备丢失，请同时更换固定密码。</p>
@forelse($devices as $device)
<form method="post" action="{{ route('me.yy.policy') }}">
 @csrf
 <input type="hidden" name="device" value="{{ $device->rdid }}">
 <strong>{{ $device->rdid }}</strong> · {{ $device->receiving ? '已注册远控 ID' : '仅控制端' }}
 <span>最近登记 {{ date('Y-m-d H:i:s T',$device->seen) }}</span>
 <button class="rd-btn" name="action" value="remove">解除绑定</button>
</form>
@empty
<p>尚无设备。请用新版客户端登录，稍候刷新。</p>
@endforelse
</div></div>
@endsection
