/// 娓犻亾鏋氫妇锛岃〃绀哄簲鐢ㄥ湪涓嶅悓鍙戞笭閬撶殑杩愯鐜銆?
/// 褰撳墠鏀寔锛歚default / xiaomi / huawei / oppo / vivo`銆?
enum Flavor {defaultFlavor}

/// 搴旂敤閰嶇疆锛堟寜娓犻亾锛夛紝闆嗕腑绠＄悊娓犻亾鐩稿叧鐨勫弬鏁帮紝濡?API 鍦板潃銆佸簲鐢?ID 涓庡睍绀哄悕绉般€?
class AppConfig {
  final Flavor flavor;
  final String apiEndpoint;
  final String appId;
  final String displayName;

  const AppConfig({
    required this.flavor,
    required this.apiEndpoint,
    required this.appId,
    required this.displayName,
  });

  /// 鎸夋笭閬撹繑鍥炲搴旂殑閰嶇疆銆?
  static AppConfig forFlavor(Flavor f) {
    switch (f) {
      case Flavor.defaultFlavor:
        return const AppConfig(
          flavor: Flavor.defaultFlavor,
          apiEndpoint: 'https://api.example.com',
          appId: 'com.example.template.default',
          displayName: 'Default',
        );}
  }
}

/// 娓犻亾鏋氫妇杞瓧绗︿覆锛堢敤浜庤矾寰勪笌鏃ュ織杈撳嚭锛夈€?
String flavorToString(Flavor f) => switch (f) {
  Flavor.defaultFlavor => 'default',};

/// 鏍￠獙娓犻亾瀛楃涓叉槸鍚﹀悎娉曪細浠呭皬鍐欏瓧姣嶃€佹暟瀛椾笌涓嬪垝绾匡紝涓斾互瀛楁瘝寮€澶淬€?
bool isValidChannel(String channel) {
  final regex = RegExp(r'^[a-z][a-z0-9_]*$');
  return regex.hasMatch(channel);
}

/// 灏嗗閮ㄤ紶鍏ョ殑娓犻亾瀛楃涓叉槧灏勪负 `Flavor`銆?
/// 鑻ラ潪娉曟垨鏈煡锛屾墦鍗版棩蹇楀苟鍥為€€鍒?`Flavor.default`銆?
Flavor flavorFromChannel(String channel) {
  final normalized = channel.trim().toLowerCase();
  if (!isValidChannel(normalized)) {
    // ignore: avoid_print
    print('Invalid channel "$channel"; falling back to "default"');
    return Flavor.defaultFlavor;
  }
  switch (normalized) {
    default:
      // ignore: avoid_print
      print('Unknown channel "$channel"; falling back to "default"');
      return Flavor.defaultFlavor;      }
}

