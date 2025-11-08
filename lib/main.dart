import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'l10n/app_localizations.dart';
import 'flavors/config.dart';
import 'common/resource_manager.dart';
import 'package:flutter_native_splash/flutter_native_splash.dart';
import 'page/splash_ad_page.dart';
import 'page/home_page.dart';

/// 应用入口：从 `--dart-define=CHANNEL` 读取渠道，并映射到 `Flavor`。
/// 将渠道信息打印到调试日志，随后根据渠道创建 `AppConfig` 并启动应用。
void main() {
  // 保留原生启动页，直到我们在 5 秒后主动移除
  final widgetsBinding = WidgetsFlutterBinding.ensureInitialized();
  FlutterNativeSplash.preserve(widgetsBinding: widgetsBinding);

  const String channel = String.fromEnvironment(
    'CHANNEL',
    defaultValue: 'default',
  );
  final Flavor flavor = flavorFromChannel(channel);
  // Print channel in build/run logs
  // ignore: avoid_print
  print(
    'Using channel: $channel (mapped to flavor: ${flavorToString(flavor)})',
  );
  runApp(MyApp(config: AppConfig.forFlavor(flavor)));
}

/// 根组件：根据渠道配置应用主题与首页。
class MyApp extends StatefulWidget {
  final AppConfig config;
  const MyApp({super.key, required this.config});

  @override
  State<MyApp> createState() => _MyAppState();
}

/// 根组件的状态：持有当前 `Locale`，用于切换语言。
class _MyAppState extends State<MyApp> {
  Locale? _locale;

  void _setLocale(Locale? locale) {
    setState(() => _locale = locale);
  }

  @override
  Widget build(BuildContext context) {
    final seedColor = ResourceManager().seedColorForFlavor(
      widget.config.flavor,
    );
    return MaterialApp(
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
      locale: _locale,
      localizationsDelegates: const [
        AppLocalizations.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: const [Locale('en'), Locale('zh')],
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: seedColor)),
      home: SplashAdPage(
        config: widget.config,
        setLocale: _setLocale,
        next: (_) => MyHomePage(config: widget.config, setLocale: _setLocale),
      ),
    );
  }
}

// 首页组件已迁移到 lib/page/home_page.dart
