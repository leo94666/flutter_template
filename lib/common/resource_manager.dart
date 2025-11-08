import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';
import '../flavors/config.dart';

/// 渠道感知的资源管理器。
///
/// 主要功能：
/// - 通用图片解析接口：支持 SVG 与位图，按渠道目录解析并带有主渠道与 common 回退；
/// - 统一的预加载/懒加载入口，避免重复解码与加载；
/// - 为各渠道提供主题种子色，页面可直观区分当前渠道；
///
/// 解析策略：
/// - 路径优先顺序：`assets/flavors/<channel>/` → `assets/flavors/main/` → `assets/common/`；
/// - 扩展名优先顺序默认：`svg > png > jpg > jpeg > webp`；
/// - 在部分平台上可能出现 `AssetManifest` 打包不稳定，额外尝试 `rootBundle.load` 回退。
class ResourceManager {
  static final ResourceManager _instance = ResourceManager._();
  ResourceManager._();
  factory ResourceManager() => _instance;

  final Map<ImageProvider, bool> _cachedImages = {};

  // 各渠道的主题种子色映射，移除/新增渠道时只需维护此表。
  static const Map<Flavor, Color> _seedColors = {
    Flavor.defaultFlavor: Colors.blue,
  };

  /// 预缓存图片资源，避免多次滚动或切换时重复解码/加载。
  /// 若同一 `ImageProvider` 已缓存，则不会重复预缓存。
  Future<void> precache(BuildContext context, ImageProvider provider) async {
    if (_cachedImages[provider] == true) return;
    await precacheImage(provider, context);
    _cachedImages[provider] = true;
  }

  /// 预加载关键资源的占位方法。
  /// 可根据业务将关键图片（如首页大图）提前调用 `precache` 以减少首帧抖动。
  Future<void> preloadCriticalAssets(BuildContext context) async {
    // Example: preload a material icon image representation (vector icons are built-in).
    // If using asset images, call: await precache(context, const AssetImage('assets/common/hero.webp'));
  }

  /// 通用的惰性加载包装器，用于在需要时才进行加载。
  Future<T> loadOnDemand<T>(Future<T> Function() loader) async {
    return loader();
  }

  /// 为各渠道提供主题种子色，便于在 UI 中直观区分当前渠道。
  Color seedColorForFlavor(Flavor f) {
    return _seedColors[f] ?? Colors.blueGrey;
  }

  /// 返回品牌图片的默认路径（仅用于简单场景），格式为 `assets/flavors/<flavor>/brand.png`。
  String brandImagePathForFlavor(Flavor f) {
    return 'assets/flavors/${flavorToString(f)}/brand.png';
  }

  /// 解析品牌图片路径，扩展名优先顺序为：`svg > png > jpg > jpeg > webp`。
  /// 优先从当前渠道目录查找，未命中则回退到 `default` 渠道目录。
  Future<String?> resolveBrandAssetPath(BuildContext context, Flavor f) async {
    final bundle = DefaultAssetBundle.of(context);
    final flavorName = flavorToString(f);
    const exts = ['svg', 'png', 'jpg', 'jpeg', 'webp'];

    // Try channel-specific assets first
    for (final ext in exts) {
      final candidate = 'assets/flavors/$flavorName/brand.$ext';
      try {
        await bundle.load(candidate);
        debugPrint('Resolved brand asset for $flavorName: $candidate');
        return candidate;
      } catch (_) {
        try {
          await rootBundle.load(candidate);
          debugPrint(
            'Resolved brand asset via rootBundle for $flavorName: $candidate',
          );
          return candidate;
        } catch (_) {
          // continue probing
        }
      }
    }

    // 回退到主渠道资源
    if (flavorName != 'default') {
      for (final ext in exts) {
        final candidate = 'assets/flavors/default/brand.$ext';
        try {
          await bundle.load(candidate);
          debugPrint('Fallback brand asset (default) resolved: $candidate');
          return candidate;
        } catch (_) {
          try {
            await rootBundle.load(candidate);
            debugPrint(
              'Fallback brand asset via rootBundle (default) resolved: $candidate',
            );
            return candidate;
          } catch (_) {
            // continue probing
          }
        }
      }
    }

    debugPrint('No brand asset found for $flavorName, returning null');
    return null;
  }

  // ===== 通用的渠道感知解析接口 =====
  /// 按渠道解析某个基础文件名的资源路径，并按照扩展名优先顺序尝试。
  /// 查找顺序：
  /// 1) `assets/flavors/<flavor>/<relativeDir>/<basename>.<ext>`
  /// 2) （可选）`assets/flavors/default/<relativeDir>/<basename>.<ext>`
  /// 3) （可选）`assets/common/<relativeDir>/<basename>.<ext>`
  Future<String?> resolveFlavorAssetPath(
    BuildContext context,
    Flavor flavor,
    String basename, {
    String? relativeDir,
    List<String>? extensions,
    bool fallbackToMain = true,
    bool includeCommon = true,
  }) async {
    final bundle = DefaultAssetBundle.of(context);
    final flavorName = flavorToString(flavor);
    final exts = extensions ?? const ['svg', 'png', 'jpg', 'jpeg', 'webp'];
    final dir = _normalizeDir(relativeDir);

    String? resolved;
    // 1) 先从当前渠道目录尝试
    resolved = await _probe(
      bundle,
      'assets/flavors/$flavorName/$dir$basename',
      exts,
      logPrefix: 'Resolved asset for $flavorName',
    );
    if (resolved != null) return resolved;

    // 2) 回退到主渠道目录
    if (fallbackToMain && flavorName != 'default') {
      resolved = await _probe(
        bundle,
        'assets/flavors/default/$dir$basename',
        exts,
        logPrefix: 'Fallback asset (default) resolved',
      );
      if (resolved != null) return resolved;
    }

    // 3) 回退到 common 目录
    if (includeCommon) {
      resolved = await _probe(
        bundle,
        'assets/common/$dir$basename',
        exts,
        logPrefix: 'Fallback asset (common) resolved',
      );
      if (resolved != null) return resolved;
    }

    debugPrint('No asset found for $flavorName/$dir$basename with exts=$exts');
    return null;
  }

  /// 便捷方法：解析位图并返回 `ImageProvider`（SVG 将返回 null）。
  Future<ImageProvider?> resolveRasterImageProvider(
    BuildContext context,
    Flavor flavor,
    String basename, {
    String? relativeDir,
    List<String>? rasterExtensions, // default png/jpg/jpeg/webp
  }) async {
    final exts = rasterExtensions ?? const ['png', 'jpg', 'jpeg', 'webp'];
    final path = await resolveFlavorAssetPath(
      context,
      flavor,
      basename,
      relativeDir: relativeDir,
      extensions: exts,
    );
    if (path == null) return null;
    return AssetImage(path);
  }

  /// 便捷组件：自动识别 SVG/位图并渲染，失败时显示占位符。
  Widget flavorAssetWidget(
    BuildContext context,
    Flavor flavor,
    String basename, {
    String? relativeDir,
    double? height,
    double? width,
    BoxFit fit = BoxFit.contain,
    Color placeholderColor = Colors.grey,
  }) {
    return FutureBuilder<String?>(
      future: resolveFlavorAssetPath(
        context,
        flavor,
        basename,
        relativeDir: relativeDir,
      ),
      builder: (context, snapshot) {
        final path = snapshot.data;
        if (path == null) {
          return Icon(
            Icons.image_not_supported,
            size: (height ?? 64),
            color: placeholderColor,
          );
        }
        if (path.endsWith('.svg')) {
          return SizedBox(
            height: height,
            width: width,
            child: SvgPicture.asset(path, fit: fit),
          );
        }
        return Image.asset(
          path,
          height: height,
          width: width,
          fit: fit,
          errorBuilder: (context, error, stack) => Icon(
            Icons.image_not_supported,
            size: (height ?? 64),
            color: placeholderColor,
          ),
        );
      },
    );
  }

  // 内部辅助方法
  String _normalizeDir(String? relativeDir) {
    if (relativeDir == null || relativeDir.isEmpty) return '';
    final trimmed = relativeDir
        .trim()
        .replaceAll(RegExp(r'^/+'), '')
        .replaceAll(RegExp(r'/+$'), '');
    return trimmed.isEmpty ? '' : '$trimmed/';
  }

  Future<String?> _probe(
    AssetBundle bundle,
    String base,
    List<String> exts, {
    String? logPrefix,
  }) async {
    for (final ext in exts) {
      final candidate = '$base.$ext';
      try {
        await bundle.load(candidate);
        if (logPrefix != null) debugPrint('$logPrefix: $candidate');
        return candidate;
      } catch (_) {
        try {
          await rootBundle.load(candidate);
          if (logPrefix != null) {
            debugPrint('$logPrefix via rootBundle: $candidate');
          }
          return candidate;
        } catch (_) {
          // keep probing
        }
      }
    }
    return null;
  }
}
