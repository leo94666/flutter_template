import '../flavors/config.dart';
import 'package:flutter/widgets.dart';
import 'resource_manager.dart';

/// 广告内容载体：要么来自本地素材，要么来自网络 URL。
class AdContent {
  final String? assetPath;
  final String? networkUrl;

  const AdContent({this.assetPath, this.networkUrl});

  bool get hasNetwork => networkUrl != null && networkUrl!.isNotEmpty;
  bool get hasAsset => assetPath != null && assetPath!.isNotEmpty;
}

/// 简易广告加载器：
/// - 优先返回渠道本地素材 `assets/flavors/<channel>/ad.*`，回退到 `brand.*`；
/// - 预留网络广告加载接口，可替换为你的网络 SDK 实现。
class AdLoader {
  Future<AdContent?> load(BuildContext context, AppConfig config) async {
    final rm = ResourceManager();
    final assetAd = await rm.resolveFlavorAssetPath(
      context,
      config.flavor,
      'ad',
    );
    if (assetAd != null) {
      return AdContent(assetPath: assetAd);
    }
    final assetBrand = await rm.resolveFlavorAssetPath(
      context,
      config.flavor,
      'brand',
    );
    if (assetBrand != null) {
      return AdContent(assetPath: assetBrand);
    }

    // 示例：接入你的网络广告平台后，返回网络 URL
    // return const AdContent(networkUrl: 'https://example.com/ad/banner.png');

    return null;
  }
}
