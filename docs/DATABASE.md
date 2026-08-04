# Conceptual Data Model

This document describes the core business entities for Performance OS at a conceptual level. It is intentionally simple and focused on the MVP goal: helping an athlete understand why a workout happened the way it did.

The design is optimized for questions such as:

- Why did my legs become heavy after 9 km?
- Why was my HR unusually high?
- How does today compare with similar workouts?
- What patterns has the athlete developed over time?

---

## 1. Athlete

### Purpose
Represents the person using the platform.

### Why this entity exists
The system is built around one athlete's personal history, not generic averages. This entity provides the identity and baseline context for all other data.

### Source(s) of data
- Manual profile input
- Optional import from connected platforms
- Manual updates over time

### Relationships with other entities
- One Athlete has many Activities
- One Athlete has many Daily Metrics records
- One Athlete has many Investigations
- One Athlete has one Athlete Model

### Suggested fields (conceptual only)
- Athlete ID
- Name
- Sport
- Discipline
- Age range or birth year
- Height and weight
- Training level
- Preferred units
- Created date

### Example record
An endurance athlete training for a marathon, with a preference for metric units and a history of frequent late-night workouts.

### Future considerations
- Multiple athletes per account
- Better profile history and onboarding data
- Preferences for analysis style and explanation tone

---

## 2. Activity

### Purpose
Represents a single workout or training session.

### Why this entity exists
This is the main unit of analysis. Most questions begin with an activity: what happened in this workout, and how does it compare to similar workouts in the past?

### Source(s) of data
- Garmin activity exports
- Training platform imports
- Manual workout entry
- Manual notes and tags

### Relationships with other entities
- Many Activities belong to one Athlete
- Each Activity may have many Daily Metrics records associated with the same day
- Each Activity may be linked to many Investigations
- Each Activity may contribute to one Athlete Model
- Each Activity can contain many Workout Segments

### Suggested fields (conceptual only)
- Activity ID
- Athlete ID
- Activity type
- Start time
- Duration
- Distance
- Elevation gain
- Planned vs actual load
- Workout description
- Feeling or subjective notes
- Tags
- Source system
- Raw data reference

### Example record
A 10 km run with 6 x 1 km intervals, completed in the morning, with a note that the athlete felt heavy after 9 km.

### Future considerations
- More detailed workout structure such as segments and laps
- Better handling of multi-sport sessions
- Stronger link to planned vs executed sessions

---

## 3. Workout Segment

### Purpose
Represents a structured part of an activity, such as a warm-up, an interval, a recovery period, or a cool-down.

### Why this entity exists
A workout is often more meaningful when analysed by parts rather than as one average. Preserving structure allows the platform to answer questions such as why a specific interval felt worse or why a warm-up was unusually hard.

### Source(s) of data
- Structured workout data from Garmin or similar sources
- Manual workout definitions
- Imported lap or segment information

### Relationships with other entities
- Many Workout Segments belong to one Activity
- Each Workout Segment may be compared with other Workout Segments from similar Activities
- Workout Segments provide evidence for Investigations and Findings

### Suggested fields (conceptual only)
- Workout Segment ID
- Activity ID
- Segment type
- Order in the workout
- Start time
- End time
- Duration
- Distance
- Elevation gain
- Effort or intensity information
- Notes or tags

### Example record
A warm-up segment lasting 10 minutes, followed by an interval segment of 6 x 1 km, then a recovery segment, then a cool-down segment.

### Future considerations
- Support for nested segments such as repeats within repeats
- Better handling of manual laps versus auto laps
- Richer comparison across historical versions of the same workout structure

---

## 4. Daily Metrics

### Purpose
Captures the athlete's daily state around workouts and recovery.

### Why this entity exists
Many performance questions cannot be explained by the workout alone. Recovery, sleep, stress, weight, and readiness often explain what happened.

### Source(s) of data
- Garmin
- Sleep tracking platforms
- HRV tools
- Resting heart rate data
- Weight logging
- Manual entries

### Relationships with other entities
- Many Daily Metrics records belong to one Athlete
- Each Daily Metrics record may relate to one Activity on the same day
- Daily Metrics provide evidence for Investigations and Findings

### Suggested fields (conceptual only)
- Daily Metrics ID
- Athlete ID
- Date
- Sleep duration
- Sleep quality
- HRV
- Resting heart rate
- Weight
- Stress or readiness score
- Daily notes
- Source system

### Example record
A day with poor sleep, elevated resting heart rate, and a weight increase compared with the previous week, preceding a difficult interval session.

### Future considerations
- More granular metrics over time
- Support for nutrition and soreness data
- Better handling of incomplete or missing data

---

## 4. Investigation

### Purpose
Represents a structured attempt to explain a specific workout or performance question.

### Why this entity exists
The platform is not just a data collector. It needs a way to represent an analysis process: what was investigated, what evidence was used, and what conclusion was reached.

### Source(s) of data
- Athlete history
- Activity data
- Daily Metrics data
- Manual notes and tags
- System-generated analysis

### Relationships with other entities
- Many Investigations belong to one Athlete
- Each Investigation is centered on one Activity
- Each Investigation can produce many Findings
- Each Investigation may use many historical Activities and Daily Metrics records as evidence

### Suggested fields (conceptual only)
- Investigation ID
- Athlete ID
- Activity ID
- Question asked
- Investigation date
- Summary of evidence used
- Status
- Confidence level
- Final conclusion

### Example record
An investigation into why the athlete's legs became heavy after 9 km during a long run, using recent sleep, HRV, cadence, and previous similar workouts as evidence.

### Future considerations
- Support for multiple investigation types
- Attachments of evidence excerpts
- Comparison against a selected group of similar workouts

---

## 5. Finding

### Purpose
Represents a single insight or explanation generated from an investigation.

### Why this entity exists
The system should produce explainable conclusions. A finding is the smallest meaningful unit of insight that can be reviewed and trusted.

### Source(s) of data
- Investigation logic
- Activity and Daily Metrics evidence
- Historical comparison patterns
- Athlete feedback

### Relationships with other entities
- Many Findings belong to one Investigation
- Each Finding may reference one or more Activities or Daily Metrics records
- Findings help shape the Athlete Model over time

### Suggested fields (conceptual only)
- Finding ID
- Investigation ID
- Type
- Title
- Explanation
- Evidence summary
- Strength or confidence
- Related metric or factor

### Example record
A finding that says the athlete's late-night sleep was lower than usual and was associated with worse perceived effort during the second half of the workout.

### Future considerations
- Ranking findings by importance
- Distinguishing observed patterns from causal claims
- Linking findings to specific evidence items

---

## 6. Athlete Model

### Purpose
Represents the athlete's learned patterns and tendencies over time.

### Why this entity exists
The product should become more useful as it learns from repeated workouts. This entity captures the athlete's emerging response profile so the system can compare current performance against their own patterns.

### Source(s) of data
- Historical Activities
- Historical Daily Metrics
- Past Investigations and Findings
- Athlete feedback and corrections

### Relationships with other entities
- One Athlete Model belongs to one Athlete
- It is built from many Activities, Daily Metrics records, Investigations, and Findings

### Suggested fields (conceptual only)
- Athlete Model ID
- Athlete ID
- Last updated date
- Known performance patterns
- Common risk factors
- Typical recovery profile
- Typical response to training load
- Notes on athlete-specific tendencies

### Example record
A model showing that this athlete often struggles in sessions after low sleep and tends to show elevated heart rate drift when training volume is high.

### Future considerations
- More sophisticated pattern detection over time
- Confidence scoring for each learned pattern
- Ability to update the model with new evidence and athlete feedback

---

## Design Notes

This model stays intentionally narrow. It is designed to support the MVP without introducing unnecessary abstraction. The most important idea is that data is not just stored for display; it is stored so the system can explain performance using evidence from the athlete's own history.
