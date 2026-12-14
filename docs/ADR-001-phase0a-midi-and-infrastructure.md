# ADR-001: תשתית Music Mentor V1.3 ומתאם MIDI (שלב 0A)

- **תאריך:** 2026-12-14
- **סטטוס:** מאושר לשלב B (שער חומרה 0B נותר **OPEN / לא אומת בחומרה**)
- **מפרט מחייב:** `Music_Mentor_Development_v1.3.md`

## הקשר
המאגר הקיים (`musicMentor`) מבוסס Python 3.12 (`292 passed, 2 skipped`), וכולל שכבת `PerformanceInput` (`SimulatedMidiInput`, `RecordedAudioInput`), מודל `Melody`/`NoteEvent`, יישור ביצוע, מודולי `lesson` בעברית, אחסון SQLite מקומי ושרת HTTP מקומי ב־`127.0.0.1`. בבדיקה נפרדת קודמת ב־Windows כבר התקבלו אירועי MIDI דרך `pygame.midi`.

בבדיקת שלב 0A ב־Windows (2026-12-14):
- `pygame 2.6.1 (SDL 2.28.4, Python 3.12.12)` הותקן כ־wheel בינארי (`init` ב־78.04ms, מחזור `quit/init` לגילוי hotplug ב־0.81ms).
- הן דרך WinMM ישירות והן דרך `pygame.midi` זוהו **`0` התקני MIDI IN פיזיים מחוברים כרגע** (רק התקני פלט של Windows: `Microsoft MIDI Mapper`, `Microsoft GS Wavetable Synth`).
- 8/8 בדיקות פרוטוקול MIDI (Active Sensing/Clock, CC64, Program Change, Note On velocity=0, חפיפה, תו חוזר בתוך 80ms, timestamp זהה ללא מזהה כפול, ניתוק ושחרור תווים, חיבור מחדש לפי שם) עברו ב**סימולציה דטרמיניסטית בלבד**.

## החלטה
1. **תשתית:** לשמר את ליבת ה־Python 3.12 הקיימת כמנוע הדטרמיניסטי (תוכן `PieceV1`, הערכה, אחסון מקומי ומתאם MIDI), ולחשוף שרת **loopback בלבד (`127.0.0.1:8085`)** עם HTTP + SSE אל ממשק דפדפן מקומי בעברית RTL.
2. **תצוגת חמשה ושמע הדגמה:** חמשה LTR מבוססת SVG/VexFlow ומקלדת וירטואלית בדפדפן, עם הדגמה בשמע ב־Web Audio API (`AudioContext.currentTime`) מאותו ציר זמן של `PieceV1` (האטה משנה tempo בלבד, ללא שינוי pitch, ועצירה מיידית ללא תווים תקועים). מנוע `app/playback` הקיים נשמר לחלופת CLI/בדיקות.
3. **מתאם MIDI ראשי (יחובר בשלבים 0B/C):** `PygameMidiInput` מאחורי ממשק `PerformanceInput`, בחירת התקן לפי שם בלבד (ללא מזהה מספרי קשיח), וטיפול בניתוק/חיבור מחדש.
4. **אבטחה:** הגשר המקומי מאזין ל־`127.0.0.1` בלבד ולעולם אינו נחשף לרשת ציבורית כברירת מחדל.

## חלופות שנדחו ותוכנית נסיגה
- **נדחו כמסלול ראשי:** המרה ל־Electron, ממשק Desktop Python (PySide6/Tkinter), או תלות בלעדית ב־Web MIDI בדפדפן.
- **Fallback #1 (MIDI):** מעבר ל־`mido` (כבר מותקן) + `python-rtmidi` מאחורי `PerformanceInput` אם `pygame.midi` יציג בעיית hotplug או יציבות ב־0B.
- **Fallback #2 (MIDI):** Web MIDI ב־Chromium/Edge על `http://127.0.0.1` המזרים אירועים מנורמלים לשרת ה־Python.
- **Fallback (שמע):** דגימות קצרות טעונות מראש ב־Web Audio או פלט מקומי לא־חוסם ב־`sounddevice`.

## מה לא נבדק עדיין (שער חומרה 0B — פתוח)
- חיבור האורגן הפיזי ב־Windows, קליטת Note On/Off ו־velocity=0 אמיתיים.
- בדיקת ערוץ קלט, split/layer, Program Change, CC64 sustain, Active Sensing/Clock, Local Control ומניעת צליל כפול.
- ניתוק פיזי וחיבור מחדש בזמן ריצה, ויציבות 5 דקות רצופות.
- מדידת השהיה ב־≥100 אירועים לכל מדד (חציון, מקסימום ו־p95): לחיצה→קליטה, קליטה→משוב חזותי (יעד p95 ≤100ms), פקודת ניגון→שמע אקוסטי (יעד p95 ≤50ms), וסטיית סנכרון שמע־תצוגה.
