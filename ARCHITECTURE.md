# MusicMentor --- Architecture

## 1. חזון המוצר

**MusicMentor** היא פלטפורמה להבנת נגינה, זיהוי מנגינות ולמידת מוזיקה.

המטרה אינה רק לענות על השאלה:

> "איזו מנגינה זו?"

אלא להתקדם לאורך שרשרת שלמה:

> "מה ניסית לנגן?" → "איך ניגנת?" → "מה כדאי לתרגל?" → "מה כדאי ללמוד
> בהמשך?"

המערכת מיועדת לקבל נגינה, שירה, שריקה או זמזום --- גם כאשר הביצוע חלקי
ולא מדויק --- לזהות את המנגינה הסבירה, להשוות את הביצוע למקור, להפיק
משוב, להציע תרגול ולעקוב אחר התקדמות לאורך זמן.

------------------------------------------------------------------------

## 2. מטרות המערכת

### מטרה 1 --- זיהוי מנגינה מתוך ביצוע לא מדויק

המשתמש מנגן או מזמזם מנגינה, אך ייתכנו:

-   תווים שגויים
-   תווים חסרים
-   תווים נוספים
-   קצב לא מדויק
-   מהירות שונה
-   סולם שונה
-   התחלה מאמצע המנגינה
-   קטע קצר בלבד

המערכת צריכה להחזיר את המנגינות הסבירות ביותר, ולא לדרוש התאמה מושלמת.

### מטרה 2 --- ניתוח הביצוע

לאחר שנמצאה מנגינת המקור, המערכת משווה בין המקור לביצוע ומסבירה:

-   אילו תווים נוגנו נכון
-   אילו תווים שגויים
-   אילו תווים הוחסרו
-   אילו תווים נוספו
-   היכן קיימות בעיות קצב או תזמון
-   אילו קטעים בוצעו היטב

### מטרה 3 --- למידה ותרגול

המערכת הופכת את הניתוח לפעולה לימודית:

-   מה לתרגל עכשיו
-   איזה קטע לחזור עליו
-   באיזו מהירות
-   איזה סוג תרגול מתאים לבעיה
-   מתי להעלות קושי

### מטרה 4 --- מעקב והסתגלות

לאורך זמן MusicMentor בונה תמונת התקדמות:

-   טעויות חוזרות
-   מיומנויות שמשתפרות
-   קטעים קשים
-   מהירות נוחה
-   שיטות תרגול שעובדות היטב
-   הצעד הלימודי הבא

### מטרה משלימה --- זיהוי הקלטה מקורית

בעתיד ניתן להוסיף גם זיהוי של שיר מתוך הקלטה מקורית בסגנון audio
fingerprinting. זו אינה מטרת הליבה של ה-MVP.

------------------------------------------------------------------------

## 3. הארכיטקטורה ברמה העליונה

``` text
                         MusicMentor
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
  MelodyMatch           Performance            Learning
Recognition Engine        Analyzer               Engine
        │                     │                     │
        └─────────────────────┼─────────────────────┘
                              ▼
                         Practice Coach
                              │
                              ▼
                         Progress Model
```

**MusicMentor** הוא המוצר כולו.

**MelodyMatch** הוא מנוע פנימי שתפקידו זיהוי וחיפוש עמום של מנגינות.

הפרדה זו חשובה: הצלחת מנוע הזיהוי היא תנאי ללמידה, אך הזיהוי אינו המוצר
כולו.

------------------------------------------------------------------------

## 4. לולאת המוצר המרכזית

``` text
PLAY
  ↓
UNDERSTAND
  ↓
IDENTIFY
  ↓
COMPARE
  ↓
EXPLAIN
  ↓
PRACTICE
  ↓
MEASURE
  ↓
ADAPT
  ↓
PLAY AGAIN
```

כל רכיב צריך להפיק מידע מובנה שהרכיב הבא יכול לצרוך.

------------------------------------------------------------------------

## 5. עקרון היסוד של MelodyMatch

MelodyMatch אינו מנוע Exact Match.

יש להתייחס אליו כאל:

> **Fuzzy Search Engine for Melodies**

לדוגמה, שני ביצועים יכולים להשתמש בתווים מוחלטים שונים אך לשמור על יחסים
דומים בין הצלילים.

לכן אין להסתמך על שמות התווים בלבד. יש לייצג כל מנגינה בכמה צורות במקביל
ולשלב ביניהן בזמן החיפוש.

------------------------------------------------------------------------

## 6. זרימת המידע

``` text
Audio / MIDI / Notes
        ↓
Audio Gateway
        ↓
Melody Transcription
        ↓
Canonical Musical Representation
        │
        ├──────────────► MelodyMatch Recognition
        │
        ├──────────────► Performance Analysis
        │
        ├──────────────► Learning Engine
        │
        └──────────────► Progress Model
```

הייצוג המוזיקלי הקנוני הוא החיבור המרכזי בין חלקי המערכת.

------------------------------------------------------------------------

## 7. Audio Gateway

הרכיב מקבל:

-   הקלטה מהמיקרופון
-   WAV
-   MP3
-   M4A
-   MIDI
-   בעתיד מקורות נוספים

סוגי ביצוע רצויים:

-   גיטרה
-   פסנתר
-   כלי נשיפה
-   שירה
-   זמזום
-   שריקה

בשלב הראשון יש להעדיף **מנגינה מונופונית** --- תו מרכזי אחד בכל רגע.

אקורדים, פוליפוניה והפרדת מספר כלים הם הרחבות עתידיות.

------------------------------------------------------------------------

## 8. Melody Transcription

תפקיד הרכיב הוא להפוך אודיו לרצף אירועים מוזיקליים.

לדוגמה:

``` text
time      pitch     duration    confidence
0.00      E4        0.42        0.94
0.44      F#4       0.36        0.87
0.82      G4        0.61        0.72
```

יש ליצור abstraction ברור:

``` python
class MelodyTranscriber:
    def transcribe(audio_path) -> TranscriptionResult:
        ...
```

אין לקשור את יתר המערכת למודל או ספריית transcription מסוימים.

יש לשמור confidence כאשר הוא זמין ולא "לתקן" בשקט תווים לא ודאיים.

------------------------------------------------------------------------

## 9. Canonical Musical Representation

כל מקור --- אודיו, MIDI, MusicXML, ABC או API חיצוני --- צריך להיות
מתורגם לאותו מודל פנימי.

דוגמה רעיונית:

``` python
Melody {
    melody_id
    title
    composer
    source

    notes
    intervals
    normalized_intervals
    contour
    rhythm
    ngrams

    metadata
}
```

עיקרון:

> מנועי הזיהוי, הניתוח והלמידה אינם צריכים לדעת אם המנגינה הגיעה במקור
> מ-MIDI, MusicXML, ABC או מקור אחר.

------------------------------------------------------------------------

## 10. ייצוגי המנגינה

### Absolute Notes

``` text
E4 F#4 G4 B4 A4 G4
```

חשוב בעיקר למשוב על ביצוע.

### Intervals

``` text
+2 +1 +4 -2 -2
```

ייצוג מרכזי לזיהוי שאינו תלוי בסולם.

### Melody Contour

``` text
UP UP UP DOWN DOWN
```

ייצוג גס ועמיד יחסית לטעויות.

### Relative Rhythm

``` text
1.0 0.8 1.4 0.8 1.0
```

יש לנרמל קצב כדי להפחית תלות במהירות הביצוע.

### N-grams

``` text
[+2,+1,+4]
[+1,+4,-2]
[+4,-2,-2]
```

מתאימים ל-candidate retrieval מהיר.

### Melody Embeddings --- עתידי

בעתיד ניתן להוסיף וקטור המתאר את המנגינה ולבצע Approximate Nearest
Neighbor Search.

אין צורך להתחיל מכאן.

------------------------------------------------------------------------

## 11. Melody Sources

אין לבנות את המערכת סביב מאגר יחיד.

יש ליצור שכבת Adapters:

``` text
MIDI collections ─────┐
MusicXML repositories ├──► Source Adapters ─► Canonical Melody
ABC collections ──────┤
Melody Search APIs ───┤
Commercial APIs ──────┘
```

מקורות אפשריים נחלקים לשתי משפחות:

### A. מאגרי תווים / MIDI

המערכת יכולה לייבא מהם מנגינות ולבנות אינדקס משלה.

זהו המסלול החשוב ביותר ל-MVP, משום שהוא מאפשר שליטה מלאה באלגוריתם
ה-fuzzy matching.

### B. שירותי Melody Search

שירותים חיצוניים שכבר מבצעים חיפוש מלודי.

אלה יכולים להצטרף בהמשך כמקורות נוספים דרך Adapter, כל עוד קיימת דרך
גישה חוקית ויציבה.

שירות שאין לו API מתאים אינו צריך להיות תלות ליבתית.

------------------------------------------------------------------------

## 12. MelodyMatch --- Search Orchestrator

המשתמש אינו בוחר באיזה מאגר לחפש.

Search Orchestrator מנהל את החיפוש:

``` text
Query
  ↓
Search Orchestrator
  │
  ├── Local Melody Index
  ├── Public Melody API
  ├── Additional Source
  └── Future Commercial Source
          ↓
    Candidate Aggregator
          ↓
      Ranking Engine
```

יש לשמור את ה-Orchestrator נפרד ממקורות המידע, כדי שניתן יהיה להוסיף
ולהסיר מקורות בלי לשכתב את המערכת.

------------------------------------------------------------------------

## 13. Progressive Search

בעתיד אין צורך להמתין שכל המקורות יסיימו.

לדוגמה:

``` text
300 ms  → Spanish Romance  71%
800 ms  → Spanish Romance  84%
1.7 sec → Spanish Romance  91%
```

או שתוצאה ראשונית תוחלף כאשר נמצאה התאמה טובה יותר.

ל-MVP ניתן להשתמש בחיפוש סינכרוני, אך הארכיטקטורה לא צריכה לחסום מעבר
לתוצאות מתעדכנות.

------------------------------------------------------------------------

## 14. Candidate Retrieval

אין לבצע השוואה עמוקה מול כל המנגינות.

החיפוש מחולק לשניים:

``` text
Large Melody Collection
        ↓
FAST RETRIEVAL
        ↓
20–100 candidates
        ↓
DEEP FUZZY MATCHING
        ↓
Top 5
```

Retrieval יכול להשתמש ב:

-   interval n-grams
-   contour n-grams
-   normalized sequences
-   approximate indexing
-   בעתיד vector search

------------------------------------------------------------------------

## 15. Fuzzy Melody Matcher

זהו לב MelodyMatch.

ממשק רעיוני:

``` python
result = matcher.compare(query, candidate)
```

יש לבחון שילוב של:

-   Edit Distance / Levenshtein
-   Sequence Alignment
-   Dynamic Time Warping
-   Interval Matching
-   Partial Sequence Matching

המנוע צריך להיות סלחני ל:

-   missing notes
-   extra notes
-   wrong notes
-   tempo changes
-   transposition
-   partial melodies
-   starting in the middle

רצוי להחזיר ציונים מפורקים:

``` json
{
  "overall": 0.82,
  "interval_score": 0.91,
  "contour_score": 0.88,
  "rhythm_score": 0.61,
  "alignment_score": 0.84
}
```

------------------------------------------------------------------------

## 16. Ranking Engine

ה-Ranking Engine הוא רכיב נפרד מה-Matcher.

בשלב הראשון המשקלים יכולים להיות ידניים ו-configurable.

לדוגמה רעיונית בלבד:

``` text
interval similarity
sequence alignment
contour similarity
rhythm similarity
source reliability
```

אין להכניס Machine Learning רק משום שהוא אפשרי. קודם יש ליצור baseline
מדיד.

------------------------------------------------------------------------

## 17. Top-K Results

בביצוע חלקי או שגוי, המערכת לא צריכה להעמיד פנים שהיא בטוחה בתוצאה אחת.

דוגמה:

``` text
1. Spanish Romance       87%
2. Lágrima               73%
3. Adelita               62%
4. Asturias              39%
5. Greensleeves          33%
```

לכן מדד מרכזי בפרויקט יהיה Top-5 Accuracy ולא רק Top-1.

------------------------------------------------------------------------

## 18. Performance Analyzer

לאחר שמנגינת המקור מזוהה, Performance Analyzer מבצע alignment בין המקור
לביצוע.

``` text
Reference: E  F# G  A  B  A  G
Played:    E  F# G     C  A  G
                    ↑  ↑
                 Missing Wrong
```

בעתיד הפלט יכלול:

-   correct notes
-   wrong notes
-   missing notes
-   extra notes
-   timing deviations
-   rhythm deviations
-   pitch deviations
-   difficult regions
-   successful regions

הפלט חייב להיות מובנה, כדי שה-Learning Engine יוכל לפעול עליו.

------------------------------------------------------------------------

## 19. Learning Engine

Learning Engine הוא חלק מליבת הארכיטקטורה, גם אם אינו חלק מה-MVP הראשון.

הוא עונה:

> "בהתחשב במה שקרה בביצוע, מה כדאי למשתמש ללמוד או לתרגל עכשיו?"

קלט לדוגמה:

``` json
{
  "melody_id": "abc123",
  "problems": [
    {
      "type": "pitch_error",
      "location": "bars_5_6",
      "severity": 0.72
    },
    {
      "type": "rhythm_instability",
      "location": "bars_8_10",
      "severity": 0.55
    }
  ]
}
```

פלט עתידי:

-   תרגול קטע מסוים
-   האטת tempo
-   תרגול מעבר בין תווים
-   תרגול קצב בלבד
-   חזרה במספר הצלחות רצופות
-   העלאת קושי לאחר הצלחה

------------------------------------------------------------------------

## 20. Practice Coach

Practice Coach הופך המלצה לתהליך אינטראקטיבי:

``` text
Listen
  ↓
Play
  ↓
Analyze
  ↓
Feedback
  ↓
Repeat
```

מצבי תרגול עתידיים:

-   note-by-note
-   phrase practice
-   slow tempo
-   rhythm only
-   difficult-region loop
-   call and response
-   progressive tempo
-   memory practice

------------------------------------------------------------------------

## 21. Progress Model

Progress Model מייצג את הלומד לאורך זמן.

הוא צריך להיות מסוגל לשמור ולגזור:

-   מנגינות שנלמדו
-   ביצועים לאורך זמן
-   טעויות חוזרות
-   מיומנויות חזקות וחלשות
-   tempo נוח
-   סוגי תרגול יעילים
-   התקדמות לפי מיומנות
-   יעדי לימוד

``` text
Performance
    ↓
Analysis
    ↓
Learning Observation
    ↓
Progress Model
    ↓
Next Practice Decision
```

------------------------------------------------------------------------

## 22. שתי לולאות למידה שונות

### System Learning

המערכת לומדת כיצד לחפש טוב יותר:

-   איזה מקור מצליח יותר בגיטרה
-   איזה אלגוריתם מצליח בזמזום
-   איזה מקור מהיר יותר
-   איזה matcher עובד טוב בשאילתות קצרות
-   כיצד לשנות ranking weights

### Student Learning

המשתמש לומד לנגן טוב יותר:

-   אילו טעויות חוזרות
-   איזה תרגול מפחית אותן
-   מתי להעלות tempo
-   מה ללמוד בהמשך

אסור לערבב בין שני סוגי הלמידה במודל הנתונים או בלוגיקה.

------------------------------------------------------------------------

## 23. Feedback Loop של מנוע החיפוש

``` text
User Query
    ↓
Search
    ↓
Candidates
    ↓
User confirms / rejects
    ↓
Search Feedback Event
    ↓
Search Telemetry
    ↓
Future Ranking / Routing Improvement
```

בשלב הראשון אין צורך ב-AI לצורך זה.

יש בעיקר לאסוף telemetry איכותי.

------------------------------------------------------------------------

## 24. Source Performance Model

לכל מקור ניתן בעתיד למדוד:

``` text
accuracy
latency
coverage
instrument performance
genre performance
availability
cost
```

כך Search Orchestrator יוכל בעתיד לבחור סדר חיפוש דינמי.

------------------------------------------------------------------------

## 25. API Boundaries

### Recognition

``` http
POST /identify
```

קלט: קובץ אודיו.

פלט:

``` json
{
  "query_id": "q123",
  "matches": [
    {
      "melody_id": "abc123",
      "title": "Spanish Romance",
      "score": 0.87
    }
  ]
}
```

### Direct Note Search

``` http
POST /identify/notes
```

נדרש כדי לבדוק את מנוע החיפוש בלי תלות ב-transcription.

### Future Performance Analysis

``` http
POST /performance/analyze
```

### Future Practice Recommendation

``` http
POST /practice/recommend
```

### Future Progress

``` http
GET /progress
```

------------------------------------------------------------------------

## 26. מבנה הקוד המוצע

היישום הראשון צריך להיות **Modular Monolith**, לא Microservices.

``` text
music-mentor/
│
├── app/
│   ├── api/
│   ├── audio/
│   ├── transcription/
│   ├── melody/
│   │
│   ├── recognition/
│   │   ├── retrieval/
│   │   ├── matching/
│   │   ├── ranking/
│   │   └── orchestration/
│   │
│   ├── sources/
│   ├── performance/
│   ├── learning/
│   ├── practice/
│   ├── progress/
│   ├── evaluation/
│   └── common/
│
├── data/
│   ├── raw/
│   ├── normalized/
│   └── benchmark/
│
├── tests/
├── scripts/
│
├── ARCHITECTURE.md
├── IMPLEMENTATION_BRIEF.md
├── IMPLEMENTATION_PLAN.md
├── README.md
└── pyproject.toml
```

המודולים `learning`, `practice` ו-`progress` קיימים ארכיטקטונית מההתחלה,
גם אם ב-MVP יש בהם רק interfaces/models מינימליים.

------------------------------------------------------------------------

## 27. MVP ראשון

ה-MVP הראשון מוכיח את MelodyMatch, אך נבנה בתוך הארכיטקטורה של
MusicMentor.

``` text
Audio
 ↓
Pitch / Note Extraction
 ↓
Canonical Melody
 ↓
Intervals + Contour + Rhythm
 ↓
Candidate Retrieval
 ↓
Fuzzy Matching
 ↓
Ranking
 ↓
Top 5
```

קלט רצוי:

-   5--30 שניות
-   גיטרה מונופונית
-   פסנתר ביד אחת
-   זמזום/שירה

------------------------------------------------------------------------

## 28. Vertical Slice ראשון

לפני עבודה משמעותית עם אודיו:

``` text
MIDI Dataset
      ↓
Canonical Melody
      ↓
Synthetic Mutation
      ↓
Fuzzy Search
      ↓
Top 5
```

Synthetic Mutation צריך ליצור:

-   transposition
-   missing notes
-   extra notes
-   wrong notes
-   partial sequence
-   tempo changes
-   different starting positions

כך ניתן לבדוק האם מנוע החיפוש עצמו עובד לפני שמערבים את בעיית
transcription.

------------------------------------------------------------------------

## 29. Benchmark

יש ליצור benchmark מתחילת הפרויקט.

התחלה אפשרית:

``` text
20 melodies
×
5 variations
≈
100 test queries
```

מדדים:

-   Top-1 Accuracy
-   Top-5 Accuracy
-   Mean Rank
-   Search Latency
-   Time-to-first-useful-result
-   בעתיד Time-to-best-result

המדד המרכזי ל-MVP:

> **Top-5 Accuracy on imperfect and partial performances**

------------------------------------------------------------------------

## 30. סיווג כשלים

כל כשל צריך להיות מסווג, ככל האפשר:

``` text
TRANSCRIPTION FAILURE
COVERAGE FAILURE
RETRIEVAL FAILURE
MATCHING FAILURE
RANKING FAILURE
```

בעתיד:

``` text
ANALYSIS FAILURE
TEACHING FAILURE
```

הפרדה זו תמנע מצב שבו מתקנים את האלגוריתם הלא נכון.

------------------------------------------------------------------------

## 31. Persistence ו-Telemetry

בשלב הראשון יש לשמור לפחות:

-   melodies
-   source metadata
-   normalized representations
-   queries
-   transcription confidence
-   retrieved candidates
-   component scores
-   final rankings
-   latency
-   benchmark runs

בהמשך:

-   performances
-   learning observations
-   practice sessions
-   skill estimates
-   progress history

------------------------------------------------------------------------

## 32. סדר פיתוח מומלץ

1.  Repository structure
2.  Canonical Melody model
3.  MIDI ingestion
4.  Normalization
5.  Synthetic mutation generator
6.  Baseline fuzzy matcher
7.  Benchmark framework
8.  Top-1 / Top-5 baseline
9.  Candidate retrieval
10. Ranking Engine
11. Improve matching
12. Audio transcription abstraction
13. Real guitar/piano/humming tests
14. Performance Analyzer prototype
15. Learning Engine prototype
16. Practice Coach
17. Progress Model
18. System-learning optimization
19. Additional public sources
20. Commercial sources only if justified by measured value

------------------------------------------------------------------------

## 33. מה לא לבנות ב-MVP

אין להתחיל עם:

-   full polyphonic transcription
-   chord recognition
-   source separation
-   finger-position analysis
-   custom large neural models
-   complex personalization
-   automatic full lesson generation
-   microservices
-   dozens of external APIs
-   commercial integrations

המערכת צריכה קודם להוכיח שהיא מסוגלת למצוא מנגינה מתוך ביצוע חלקי ולא
מושלם.

------------------------------------------------------------------------

## 34. הרחבת מקורות בהמשך

לאחר baseline עובד:

``` text
                     Query
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
     Local Index   Public APIs   Other Sources
          │            │            │
          └────────────┼────────────┘
                       ▼
                Candidate Aggregator
                       ↓
                  MelodyMatch
```

אם בעתיד מקורות מסחריים משפרים באופן משמעותי accuracy או coverage, ניתן
להוסיף אותם דרך Adapter בלי לשנות את ליבת המערכת.

------------------------------------------------------------------------

## 35. Pre-mortem

נניח שהפרויקט נכשל. הסיבות הסבירות ביותר:

### 1. Transcription חלש

ה-Fuzzy Matcher טוב, אבל התווים שחולצו מהגיטרה או מהזמזום אינם נכונים.

**איתות מוקדם:** חיפוש מתוך MIDI עובד היטב, אך הקלטות אמיתיות נכשלות.

**הפחתת סיכון:** תמיד לשמור מסלול בדיקה ישיר של `/identify/notes`.

### 2. Coverage נמוך

האלגוריתם טוב, אבל המנגינה אינה קיימת במקורות.

**איתות מוקדם:** מנגינות ידועות באינדקס מזוהות היטב, אך שאילתות מהעולם
האמיתי אינן נמצאות.

**הפחתת סיכון:** למדוד Coverage Failure בנפרד ולהרחיב מקורות רק על סמך
נתונים.

### 3. Matcher רגיש מדי

המערכת מזהה ביצועים כמעט מושלמים בלבד.

**איתות מוקדם:** accuracy נופל בחדות כאשר מוחקים או משנים מספר תווים.

**הפחתת סיכון:** benchmark מכוון של ביצועים פגומים וחלקיים מהיום הראשון.

### 4. מורכבות מוקדמת

הפרויקט משקיע ב-APIs, ML ומיקרו-שירותים לפני שיש baseline.

**איתות מוקדם:** הרבה תשתית ומעט מדדי זיהוי.

**הפחתת סיכון:** כל הרחבה משמעותית חייבת להצדיק את עצמה מול benchmark.

### 5. הזיהוי מצליח אבל המוצר אינו מלמד

MelodyMatch הופך למוצר בפני עצמו והחלק הלימודי נדחה שוב ושוב.

**איתות מוקדם:** מודל הנתונים וה-APIs מתמקדים רק ב-search ואין
Performance/Learning boundaries.

**הפחתת סיכון:** לשמור מההתחלה את Performance Analyzer, Learning Engine,
Practice Coach ו-Progress Model כגבולות ארכיטקטוניים מפורשים, ולהתחיל
prototype של Performance Analyzer מיד לאחר שהזיהוי מגיע לרמת baseline
שימושית.

------------------------------------------------------------------------

## 36. תפקיד מסמכי הפרויקט

### ARCHITECTURE.md

זהו המסמך הנוכחי.

הוא מגדיר:

-   חזון
-   גבולות מערכת
-   רכיבים
-   זרימת מידע
-   עקרונות ארכיטקטוניים
-   כיוון ההתפתחות לטווח ארוך

הוא אמור להיות יציב יחסית.

### IMPLEMENTATION_BRIEF.md

מגדיר לקודקס:

-   אילו עקרונות הנדסיים לשמור
-   מה לבנות עכשיו
-   מה לא לבנות
-   כיצד למדוד הצלחה

### IMPLEMENTATION_PLAN.md

מסמך עבודה חי שקודקס יוצר ומתחזק לאחר קריאת הארכיטקטורה ובדיקת
ה-repository.

הוא כולל:

-   milestone נוכחי
-   משימות
-   ניסויים
-   החלטות
-   benchmark results
-   בעיות פתוחות
-   הצעד הבא

------------------------------------------------------------------------

## 37. עקרון סופי

MusicMentor אינו רק מנוע לזיהוי שירים.

המערכת צריכה להתפתח בסדר הבא:

``` text
What melody is this?
        ↓
What were you trying to play?
        ↓
How did you play it?
        ↓
What should you practice?
        ↓
What are you improving?
        ↓
What should you learn next?
```

**MelodyMatch הוא מנוע הזיהוי של MusicMentor --- לא MusicMentor כולו.**
