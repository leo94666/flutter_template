import 'package:flutter/material.dart';
import '../flavors/config.dart';
import '../main.dart';

void main() {
  runApp(MyApp(config: AppConfig.forFlavor(Flavor.defaultFlavor)));
}
