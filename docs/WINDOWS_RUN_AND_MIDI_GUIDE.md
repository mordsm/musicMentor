# הוראות הרצה ב־Windows וחיבור אורגן MIDI (Music Mentor V1.3)

## 1. הפעלת היישום המקומי ב־Windows
השרת מאזין ל־**`127.0.0.1` בלבד (loopback)** ואינו נחשף לרשת הציבורית.

```powershell
Set-Location c:\workspace\musicMentor
& .\.venv\Scripts\python.exe tools\mentor_web_server.py --host 127.0.0.1 --port 8085
```

לאחר ההפעלה פתחו בדפדפן (Chrome / Edge):
- `http://127.0.0.1:8085/`

### אחסון נתוני פרופילים מקומי
- נתוני שני הפרופילים המבודדים (`לומד 1` ו־`לומד 2`) נשמרים מקומית בלבד בקובץ:
  `c:\workspace\musicMentor\data\local_profiles\music_mentor_v1.sqlite3`
- לא נשמר זרם MIDI גולמי ולא נשלחים נתונים לשירות חיצוני.
- ניתן לייצא או לאפס כל פרופיל בנפרד מתוך סרגל הפרופילים בראש המסך.

---

## 2. התקנת תמיכת MIDI חיה (`pygame.midi`) וחיבור האורגן
1. התקינו את התלות האופציונלית `midi` (`pygame>=2.6`) בתוך סביבת הפרויקט:
   ```powershell
   Set-Location c:\workspace\musicMentor
   uv sync --extra midi
   ```
2. חברו את האורגן למחשב בכבל USB-MIDI והדליקו את האורגן.
3. בממשק הדפדפן (`http://127.0.0.1:8085/`), תחת **״מצב עבודה וחיבור MIDI״**:
   - לחצו **״רענן התקנים״**.
   - בחרו את האורגן **לפי שמו** (אין מזהה מספרי קשיח), ובמידת הצורך בחרו ערוץ MIDI מתאים (ברירת מחדל: כל הערוצים).
   - לחצו **״חבר התקן״**.
4. אם מתרחש ניתוק כבל USB באמצע תרגיל, הניסיון מושהה ואינו נספר כציון. חברו את הכבל, לחצו **״רענן התקנים״** ו־**״חבר התקן״** מחדש.

---

## 3. הרצת שער חומרה 0B (חובה לפני ניסוי תלמידים)
לפני תחילת ניסוי עם הלומדים על האורגן הפיזי, הריצו את בדיקת החומרה הייעודית:

```powershell
Set-Location c:\workspace\musicMentor

# 1. בדיקת זיהוי שם האורגן ב-Windows
& .\.venv\Scripts\python.exe tools\check_midi_hardware_0b.py --list

# 2. מבחן יציבות ואירועים למשך 5 דקות (300 שניות)
& .\.venv\Scripts\python.exe tools\check_midi_hardware_0b.py --device "<שם האורגן>" --duration 300
```

במהלך בדיקת 0B ודאו ידנית:
- קליטת `Note On`, `Note Off` ו־`Note On` בעוצמה `0`.
- סינון הודעות `Active Sensing`, `Clock`, `Program Change` ו־`CC64 Sustain` (פדאל אינו נספר כתו ואינו מאריך משך לחיצה פיזית).
- מצבי `Split/Layer` באורגן ובחירת ערוץ קלט מתאים.
- **Local Control ומניעת צליל כפול:** אל תשנו `Local Control` אוטומטית מהקוד — בדקו ידנית מצב שמע יחיד נקי (למשל שמע מהאורגן בלבד או מהמחשב בלבד) והחזירו הגדרות אם שונו.
- ניתוק פיזי של כבל ה־USB וחיבור מחדש לפי שם.
- מדידת השהיה ב־≥100 אירועים לכל מדד (חציון, מקסימום ו־p95; יעד קליטה→חזותי `p95 ≤ 100ms`, יעד פקודה→שמע `p95 ≤ 50ms`).

---

## 4. הרצת בדיקות אוטומטיות
```powershell
Set-Location c:\workspace\musicMentor
& .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```
