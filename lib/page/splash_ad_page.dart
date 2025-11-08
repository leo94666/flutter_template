import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_native_splash/flutter_native_splash.dart';
import 'package:flutter/services.dart';
import '../flavors/config.dart';
import '../common/resource_manager.dart';
import '../common/ad_loader.dart';

/// 启动广告页：
/// - 顶部/中部为广告展示区域（优先展示渠道预置素材；预留网络广告接口）；
/// - 右下角为倒计时跳过按钮，精确计时 5 秒，每秒更新；
/// - 支持用户点击跳过，立即终止倒计时并进入主界面。
class SplashAdPage extends StatefulWidget {
  final AppConfig config;
  final void Function(Locale? locale) setLocale;
  final Duration countdown;
  final WidgetBuilder next; // 跳转目标页面构建器

  const SplashAdPage({
    super.key,
    required this.config,
    required this.setLocale,
    required this.next,
    this.countdown = const Duration(seconds: 5),
  });

  @override
  State<SplashAdPage> createState() => _SplashAdPageState();
}

class _SplashAdPageState extends State<SplashAdPage> {
  late DateTime _endTime;
  late Timer _timer;
  int _secondsLeft = 0;
  String? _adAssetPath; // 本地预置素材路径（优先）
  String? _adNetworkUrl; // 预留：网络广告 URL
  bool _navigated = false;
  // 轮播相关
  late PageController _pageController;
  Timer? _carouselTimer;
  int _currentPage = 0;
  List<String> _carouselAssets = [];

  @override
  void initState() {
    super.initState();
    _secondsLeft = widget.countdown.inSeconds;
    _endTime = DateTime.now().add(widget.countdown);
    _pageController = PageController();

    // 延迟 800ms 移除原生启动页，随后展示 Flutter 启动广告页
    Future.delayed(const Duration(milliseconds: 100), () {
      FlutterNativeSplash.remove();
    });

    // 异步解析广告素材（作为回退）并尝试预加载；并解析本地轮播素材
    _resolveAd();
    _resolveCarouselAssets();

    // 每秒精确更新倒计时文本；到时自动跳转
    _timer = Timer.periodic(const Duration(seconds: 1), _onTick);
  }

  Future<void> _resolveAd() async {
    final loader = AdLoader();
    final content = await loader.load(context, widget.config);
    setState(() {
      _adAssetPath = content?.assetPath;
      _adNetworkUrl = content?.networkUrl;
    });

    // 资源预加载：提升显示性能
    if (_adAssetPath != null && !_adAssetPath!.endsWith('.svg')) {
      // 仅对位图进行预加载；SVG 不需要 precache。
      precacheImage(AssetImage(_adAssetPath!), context).catchError((_) {});
    }
    if (_adNetworkUrl != null) {
      precacheImage(NetworkImage(_adNetworkUrl!), context).catchError((_) {});
    }
  }

  void _onTick(Timer _) {
    final now = DateTime.now();
    final remaining = _endTime.difference(now);
    final secs = remaining.inMilliseconds <= 0
        ? 0
        : ((remaining.inMilliseconds + 999) ~/ 1000); // 向上取整，保证文案同步
    if (!mounted) return;
    setState(() => _secondsLeft = secs);
    if (secs <= 0) {
      _navigateNext();
    }
  }

  void _navigateNext() {
    if (_navigated) return;
    _navigated = true;
    _timer.cancel();
    // 跳转到主界面
    Navigator.of(
      context,
    ).pushReplacement(MaterialPageRoute(builder: widget.next));
  }

  @override
  void dispose() {
    _timer.cancel();
    _carouselTimer?.cancel();
    _pageController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final seedColor = ResourceManager().seedColorForFlavor(
      widget.config.flavor,
    );

    return Scaffold(
      backgroundColor: theme.colorScheme.surface,
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            return Stack(
              children: [
                // 广告区域：占主要部分
                Positioned.fill(
                  child: Padding(
                    padding: const EdgeInsets.all(16.0),
                    child: _buildAdContent(seedColor),
                  ),
                ),

                // 右下角跳过倒计时按钮
                Positioned(
                  right: 16,
                  bottom: 16,
                  child: ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: seedColor,
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(20),
                      ),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                    ),
                    onPressed: _navigateNext,
                    child: Text('$_secondsLeft秒 · 跳过'),
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildAdContent(Color seedColor) {
    // 优先展示本地 5 张图片轮播；若无素材则回退到广告/品牌图逻辑
    if (_carouselAssets.isNotEmpty) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: PageView.builder(
          controller: _pageController,
          itemCount: _carouselAssets.length,
          itemBuilder: (context, index) {
            final path = _carouselAssets[index];
            return Image.asset(
              path,
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => _adPlaceholder(seedColor),
            );
          },
        ),
      );
    }

    // 回退逻辑：优先网络，其次本地素材，最后占位
    if (_adNetworkUrl != null) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: Image.network(
          _adNetworkUrl!,
          fit: BoxFit.cover,
          loadingBuilder: (context, child, progress) {
            if (progress == null) return child;
            return _adPlaceholder(seedColor);
          },
          errorBuilder: (_, __, ___) => _adPlaceholder(seedColor),
        ),
      );
    }
    if (_adAssetPath != null) {
      if (_adAssetPath!.endsWith('.svg')) {
        // 使用 ResourceManager 提供的 SVG 解析组件以保持风格一致
        return ResourceManager().flavorAssetWidget(
          context,
          widget.config.flavor,
          'ad',
          fit: BoxFit.contain,
          placeholderColor: seedColor,
        );
      }
      return ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: Image.asset(
          _adAssetPath!,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => _adPlaceholder(seedColor),
        ),
      );
    }
    // 回退到品牌图或占位
    return _adPlaceholder(seedColor);
  }

  Widget _adPlaceholder(Color seedColor) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: seedColor.withOpacity(0.08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: seedColor.withOpacity(0.24)),
      ),
      child: const Center(
        child: Icon(Icons.image, size: 56, color: Colors.grey),
      ),
    );
  }

  Future<void> _resolveCarouselAssets() async {
    final bundle = DefaultAssetBundle.of(context);
    const names = ['1', '2', '3', '4', '5'];
    const exts = ['jpg', 'jpeg', 'png', 'webp'];
    final found = <String>[];

    for (final base in names) {
      String? hit;
      for (final ext in exts) {
        final candidate = 'assets/common/$base.$ext';
        try {
          await bundle.load(candidate);
          hit = candidate;
          break;
        } catch (_) {
          try {
            await rootBundle.load(candidate);
            hit = candidate;
            break;
          } catch (_) {
            // keep probing
          }
        }
      }
      if (hit != null) {
        found.add(hit);
      }
    }

    // 若数量不足 5，则将已找到的图片循环填充到 5 张，保证轮播数量
    if (found.isNotEmpty && found.length < 5) {
      final needed = 5 - found.length;
      for (int i = 0; i < needed; i++) {
        found.add(found[i % found.length]);
      }
    }

    // 若完全未找到，则尝试回退到品牌图，重复填充 5 张
    if (found.isEmpty) {
      final brand = await ResourceManager().resolveFlavorAssetPath(
        context,
        widget.config.flavor,
        'brand',
      );
      if (brand != null) {
        for (int i = 0; i < 5; i++) {
          found.add(brand);
        }
      }
    }

    if (!mounted) return;
    setState(() {
      _carouselAssets = found;
    });

    // 预缓存提升显示性能
    for (final path in _carouselAssets) {
      if (!path.endsWith('.svg')) {
        precacheImage(AssetImage(path), context).catchError((_) {});
      }
    }

    // 启动轮播定时器
    if (_carouselAssets.isNotEmpty) {
      _startCarouselTimer();
    }
  }

  void _startCarouselTimer() {
    _carouselTimer?.cancel();
    _currentPage = 0;
    _carouselTimer = Timer.periodic(const Duration(milliseconds: 1500), (_) {
      if (!mounted || _carouselAssets.isEmpty) return;
      _currentPage = (_currentPage + 1) % _carouselAssets.length;
      _pageController.animateToPage(
        _currentPage,
        duration: const Duration(milliseconds: 350),
        curve: Curves.easeInOut,
      );
    });
  }
}
