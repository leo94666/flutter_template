// ignore: unused_import
import 'package:intl/intl.dart' as intl;
import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Chinese (`zh`).
class AppLocalizationsZh extends AppLocalizations {
  AppLocalizationsZh([String locale = 'zh']) : super(locale);

  @override
  String get appTitle => 'template';

  @override
  String helloWorld(String name) {
    return '你好，$name！';
  }

  @override
  String currentFlavor(String flavor) {
    return '当前渠道：$flavor';
  }

  @override
  String get languageName => '中文';

  @override
  String get switchToEnglish => 'Switch to English';

  @override
  String get switchToChinese => '切换到中文';
}
