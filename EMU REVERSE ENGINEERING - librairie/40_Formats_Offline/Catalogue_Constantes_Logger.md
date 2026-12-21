# Catalogue Constantes Logger

## Objectif

Fixer dans la librairie le catalogue documentaire des constantes logger EMU visibles dans les ressources officielles, puis separer explicitement le sous-ensemble `106` canaux deja ferme sur `LG2` v3 et sur le runtime live long, du reliquat documente mais hors trame live fermee.

## Perimetre

- Inclus: IDs `1101..1221`, labels issus des ressources `US/JP`, appartenance ou non a la sequence `106` canaux `LG2/live`, distinction entre canaux exposes et canaux seulement documentes.
- Exclu: labels de valeur ou d'option hors catalogue logger, dont `1250..1254` et `1281..1288`.

## Faits etablis

- Confirme: les ressources `e-manage2US.txt` et `e-manage2JP.txt` portent un catalogue logger continu de `121` IDs documentes, de `1101` a `1221`.
- Confirme: la sequence `LG2` v3 et la trame runtime longue fermee dans le workspace n'exposent que `106` canaux, ordonnes `1101..1177` puis `1182..1210`.
- Confirme: les IDs `1178..1181` et `1211..1221` sont documentes, mais absents de la trame `106` canaux actuellement fermee cote disque et cote runtime live.
- Confirme: `1219..1221` restent des canaux documentes hors record `LG2` v3 ferme; le workspace ne les traite pas comme des slots live etablis.
- Archive: `1250..1254` et `1281..1288` sont des labels de valeur, d'option ou de selection capteur. Ils ne doivent pas etre melanges au catalogue logger principal.

## Mecanismes/Structures

### Repartition documentaire

| Groupe | IDs | Compte | Etat |
|---|---|---:|---|
| Sequence live/LG2 fermee | `1101..1177`, `1182..1210` | `106` | Confirme |
| Constantes documentees hors trame live fermee | `1178..1181`, `1211..1221` | `15` | Confirme |
| Labels hors catalogue logger | `1250..1254`, `1281..1288` | `13` | Archive |

### Sequence live/LG2 fermee

| Idx live | ID | Libelle | Unite |
|---:|---:|---|---|
| 0 | 1101 | Engine Speed | rpm |
| 1 | 1102 | Airflow Adjustment | % |
| 2 | 1103 | Throttle Position | % |
| 3 | 1104 | Airflow Input | V |
| 4 | 1105 | Airflow Input | Hz |
| 5 | 1106 | Airflow Input 2 | V |
| 6 | 1107 | Airflow Output | V |
| 7 | 1108 | Airflow Output | Hz |
| 8 | 1109 | I/J Input Duration | - |
| 9 | 1110 | I/J Input Duty cycle | - |
| 10 | 1111 | I/J Output Duration | - |
| 11 | 1112 | I/J Output Duty cycle | - |
| 12 | 1113 | I/J Adjustment Map | % |
| 13 | 1114 | I/J Adjustment Map | ms |
| 14 | 1115 | Sub I/J Duration | ms |
| 15 | 1116 | Sub I/J Duty cycle | % |
| 16 | 1117 | Ignition Adjustment Map | - |
| 17 | 1118 | VTEC IN | - |
| 18 | 1119 | NVCS | - |
| 19 | 1120 | Charge Efficiency | - |
| 20 | 1121 | Volumentric Efficiency | - |
| 21 | 1122 | Throttle Voltage | - |
| 22 | 1123 | Ignition Timing | - |
| 23 | 1124 | Pressure Sensor | V |
| 24 | 1125 | Pressure Sensor | kPa |
| 25 | 1126 | Pressure Sensor | kg/cm2 |
| 26 | 1127 | Pressure Sensor | mmHg |
| 27 | 1128 | Pressure Sensor | PSI |
| 28 | 1129 | Vehicle Speed Input | - |
| 29 | 1130 | Vehicle Speed Output | - |
| 30 | 1131 | GReddy Pressure Sensor | kPa |
| 31 | 1132 | GReddy Pressure Sensor | kg/cm2 |
| 32 | 1133 | GReddy Pressure Sensor | mmHg |
| 33 | 1134 | GReddy Pressure Sensor | PSI |
| 34 | 1135 | GReddy Ait Intake Temp Sensor | C |
| 35 | 1136 | GReddy Ait Intake Temp Sensor | F |
| 36 | 1137 | GReddy Water Intake Temp Sensor | C |
| 37 | 1138 | GReddy Water Intake Temp Sensor | F |
| 38 | 1139 | GReddy Oil Intake Temp Sensor | C |
| 39 | 1140 | GReddy Oil Intake Temp Sensor | F |
| 40 | 1141 | A/F Meter | V |
| 41 | 1142 | Multi Switching System | - |
| 42 | 1143 | Auxilery Switch | - |
| 43 | 1144 | Factory Pressure Sensor | kPa |
| 44 | 1145 | Factory Pressure Sensor | kg/cm2 |
| 45 | 1146 | Factory Pressure Sensor | mmHg |
| 46 | 1147 | Factory Pressure Sensor | PSI |
| 47 | 1148 | Other | V |
| 48 | 1149 | Water Temp | C |
| 49 | 1150 | Water Temp | F |
| 50 | 1151 | Intake Temp | C |
| 51 | 1152 | Intake Temp | F |
| 52 | 1153 | Knock Sensor 1 | - |
| 53 | 1154 | Knock Sensor 2 | - |
| 54 | 1155 | Pressure | - |
| 55 | 1156 | Accelerator | - |
| 56 | 1157 | Pressure | - |
| 57 | 1158 | Accelerator | - |
| 58 | 1159 | Throttle | - |
| 59 | 1160 | TURBO | kPa |
| 60 | 1161 | TURBO | kg/cm2 |
| 61 | 1162 | TURBO | mmHg |
| 62 | 1163 | TURBO | PSI |
| 63 | 1164 | WATER TEMP | C |
| 64 | 1165 | WATER TEMP | F |
| 65 | 1166 | OIL TEMP | C |
| 66 | 1167 | OIL TEMP | F |
| 67 | 1168 | TEMP | C |
| 68 | 1169 | TEMP | F |
| 69 | 1170 | OIL PRESS | kPa |
| 70 | 1171 | OIL PRESS | kg/cm2 |
| 71 | 1172 | OIL PRESS | mmHg |
| 72 | 1173 | OIL PRESS | PSI |
| 73 | 1174 | FUEL PRESS | kPa |
| 74 | 1175 | FUEL PRESS | kg/cm2 |
| 75 | 1176 | FUEL PRESS | mmHg |
| 76 | 1177 | FUEL PRESS | PSI |
| 77 | 1182 | Auxiliary Output | - |
| 78 | 1183 | Throttle Opening Rate | - |
| 79 | 1184 | RPM Change Rate | - |
| 80 | 1185 | REMOTE SWITCH | - |
| 81 | 1186 | AAC Duty | - |
| 82 | 1187 | Relay Water Temp | - |
| 83 | 1188 | Relay Intake Temp | - |
| 84 | 1189 | Relay Warning | - |
| 85 | 1190 | Valve Timing | - |
| 86 | 1191 | Sub I/J Adjustment | % |
| 87 | 1192 | Sub I/J Adjustment | ms |
| 88 | 1193 | Pressure | kPa |
| 89 | 1194 | Pressure | kg/cm2 |
| 90 | 1195 | Pressure | mmHg |
| 91 | 1196 | Pressure | PSI |
| 92 | 1197 | I/J (P) Input Duration | - |
| 93 | 1198 | I/J (P) Input Duty cycle | - |
| 94 | 1199 | I/J (P) Output Duration | - |
| 95 | 1200 | I/J (P) Output Duty cycle | - |
| 96 | 1201 | I/J (S) Input Duration | - |
| 97 | 1202 | I/J (S) Input Duty cycle | - |
| 98 | 1203 | I/J (S) Output Duration | - |
| 99 | 1204 | I/J (S) Output Duty cycle | - |
| 100 | 1205 | I/J (P2) Input Duration | - |
| 101 | 1206 | I/J (P2) Input Duty cycle | - |
| 102 | 1207 | I/J (P2) Output Duration | - |
| 103 | 1208 | I/J (P2) Output Duty cycle | - |
| 104 | 1209 | Ignition Timing (L) | - |
| 105 | 1210 | Ignition Timing (T) | - |

### Constantes documentees hors trame live fermee

| ID | Libelle | Unite | Statut |
|---:|---|---|---|
| 1178 | EXT.TEMP | C | Confirme: documente, absent de la trame live `106` |
| 1179 | EXT.TEMP | F | Confirme: documente, absent de la trame live `106` |
| 1180 | AIR/FUEL | - | Confirme: documente, absent de la trame live `106` |
| 1181 | Rebic4 | - | Confirme: documente, absent de la trame live `106` |
| 1211 | IN Valve Timing ECU Value | - | Confirme: documente, absent de la trame live `106` |
| 1212 | IN Valve Timing MAP Value | - | Confirme: documente, absent de la trame live `106` |
| 1213 | IN Valve Timing Measured Value | - | Confirme: documente, absent de la trame live `106` |
| 1214 | EX Valve Timing ECU Value | - | Confirme: documente, absent de la trame live `106` |
| 1215 | EX Valve Timing MAP Value | - | Confirme: documente, absent de la trame live `106` |
| 1216 | EX Valve Timing Measured Value | - | Confirme: documente, absent de la trame live `106` |
| 1217 | VVTL-i | - | Confirme: documente, absent de la trame live `106` |
| 1218 | VTEC | - | Confirme: documente, absent de la trame live `106` |
| 1219 | A/F Measured Value 1 | - | Confirme: canal documente hors record `LG2` v3 ferme |
| 1220 | A/F Measured Value 2 | - | Confirme: canal documente hors record `LG2` v3 ferme |
| 1221 | A/F MAP Value | - | Confirme: canal documente hors record `LG2` v3 ferme |

## Inconnues

- Correlation partielle: le chemin runtime exact qui exposerait `1211..1218` n'est pas ferme dans le workspace actuel.
- Correlation partielle: `1219..1221` restent documentes, mais le chemin natif qui les calcule ou les transporte hors de la trame `106` canaux n'est pas encore clos.
- Hypothese de travail: les IDs `1178..1181` relevent d'un autre mode d'exposition runtime ou d'une variante logger non encore rejouee, pas de la trame live longue fermee ici.

## Implications pratiques

- Un moniteur live evidence-backed peut afficher sans reserve les `106` canaux de la trame longue `A2 08`, en reutilisant l'ordre `LG2` v3 ferme dans le workspace.
- Les `15` constantes documentees hors trame live doivent rester visibles dans la documentation et dans l'UI comme canaux documentes non exposes, pas comme mesures live closes.
- Le couple `Catalogue_Constantes_Logger.md` plus `notes/livrables/lg2_14_09_2025_17l100/channel_catalog.csv` fournit maintenant la reference courte cote librairie et la reference machine-lisible cote extraction.

## Sources amont

- `original_software GReddy e-manage Ultimate/e-manage2US.txt`
- `original_software GReddy e-manage Ultimate/e-manage2JP.txt`
- `EMU REVERSE ENGINEERING - librairie/40_Formats_Offline/LG2_Format_V3.md`
- `notes/livrables/lg2_14_09_2025_17l100/channel_catalog.csv`
- `rebuild_client/src/emu_client/lg2.py`