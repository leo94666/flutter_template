import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import '../flavors/config.dart';
import '../common/resource_manager.dart';
import '../l10n/app_localizations.dart';

/// 首页组件：展示当前渠道与品牌图，并提供语言切换按钮。
class MyHomePage extends StatefulWidget {
  final AppConfig config;
  final void Function(Locale? locale) setLocale;
  const MyHomePage({super.key, required this.config, required this.setLocale});

  @override
  State<MyHomePage> createState() => _MyHomePageState();
}

class _MyHomePageState extends State<MyHomePage> {
  int _counter = 0;

  @override
  Widget build(BuildContext context) {
    final seedColor = ResourceManager().seedColorForFlavor(
      widget.config.flavor,
    );
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Theme.of(context).colorScheme.inversePrimary,
        title: Text(AppLocalizations.of(context).appTitle),
      ),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: <Widget>[
            // Visual flavor indicator
            Chip(
              label: Text('Flavor: ${flavorToString(widget.config.flavor)}'),
              backgroundColor: seedColor.withOpacity(0.12),
              avatar: CircleAvatar(
                backgroundColor: seedColor,
                child: const Icon(Icons.store, color: Colors.white, size: 18),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(
                context,
              ).currentFlavor(flavorToString(widget.config.flavor)),
            ),
            const SizedBox(height: 12),
            // 品牌图（渠道感知）：优先渲染 SVG，位图作为回退；未找到时显示占位图标。
            FutureBuilder<String?>(
              future: ResourceManager().resolveFlavorAssetPath(
                context,
                widget.config.flavor,
                'brand',
              ),
              builder: (context, snapshot) {
                final path = snapshot.data;
                if (path == null) {
                  return Icon(
                    Icons.image_not_supported,
                    size: 64,
                    color: seedColor,
                  );
                }
                if (path.endsWith('.svg')) {
                  return SvgPicture.asset(path, height: 140);
                }
                return SizedBox(
                  height: 140,
                  child: Image.asset(
                    path,
                    fit: BoxFit.contain,
                    errorBuilder: (context, error, stack) => Icon(
                      Icons.image_not_supported,
                      size: 64,
                      color: seedColor,
                    ),
                  ),
                );
              },
            ),
            const SizedBox(height: 12),
            Text(AppLocalizations.of(context).helloWorld('Flutter')),
            Text(
              '$_counter',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
            const SizedBox(height: 24),
            Wrap(
              spacing: 12,
              children: [
                ElevatedButton(
                  onPressed: () => widget.setLocale(const Locale('en')),
                  child: Text(AppLocalizations.of(context).switchToEnglish),
                ),
                ElevatedButton(
                  onPressed: () => widget.setLocale(const Locale('zh')),
                  child: Text(AppLocalizations.of(context).switchToChinese),
                ),
              ],
            ),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: () => setState(() => _counter++),
        tooltip: 'Increment',
        child: const Icon(Icons.add),
      ), // This trailing comma makes auto-formatting nicer for build methods.
    );
  }
}
