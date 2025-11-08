// ignore: unused_import
import 'package:intl/intl.dart' as intl;
import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'template';

  @override
  String helloWorld(String name) {
    return 'Hello, $name!';
  }

  @override
  String currentFlavor(String flavor) {
    return 'Current flavor: $flavor';
  }

  @override
  String get languageName => 'English';

  @override
  String get switchToEnglish => 'Switch to English';

  @override
  String get switchToChinese => '切换到中文';
}
