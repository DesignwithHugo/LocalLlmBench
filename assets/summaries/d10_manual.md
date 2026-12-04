# Operations Manual: Kestrova KX-640 Additive Fleet, Hall 3

**Cooperativa de Manufactura Valle Sereno, S.C. de R.L. de C.V.**

Plant: Villa Corundo, Guanajuato, Mexico

Document number: VS-OPS-AM-001

Edition: 4 (revision 4.2, see Chapter 13)

Owner: Technical Committee, Additive Manufacturing Area

Applies to: all Kestrova KX-640 and KX-640HT printers operated by the cooperative, their enclosures, dryers, extraction hoods and the Hall 3 print floor

---

## Document control

| Item | Value |
|---|---|
| Document title | Operations Manual: Kestrova KX-640 Additive Fleet, Hall 3 |
| Document number | VS-OPS-AM-001 |
| Current edition | 4 |
| Current revision | 4.2 |
| Classification | Internal. May be shown to visiting auditors and to the manufacturer's field engineers |
| Controlled copies | Hall 3 operator desk (printed, red binder); maintenance cage (printed, grey binder); cooperative intranet (PDF) |
| Approved by | Technical Committee, minutes TC-2026-11 |
| Safety review | Health and Safety Coordination |

Printed copies are uncontrolled once removed from the binders listed above. Before relying on a printed page, check the revision number in the footer against the intranet copy. The full revision log, including changes that have been approved but not yet carried into the body of this edition, is kept in Chapter 13 at the end of this manual. Readers must check Chapter 13 before applying any limit or interval taken from the body text.

---

## Contents

1. About this manual
2. Safety
3. Fleet description and specifications
4. Facility and installation requirements
5. Materials
6. Daily operation
7. Maintenance
8. Troubleshooting and recovery
9. Emergency procedures
10. Service bulletins and fleet notices
11. Training, authorization and records
12. Appendices (A: Glossary; B: Forms; C: Torque and consumables reference)
13. Revision log

---

## 1. About this manual

### 1.1 Purpose

This manual tells operators, maintenance technicians and supervisors how to run the cooperative's additive manufacturing fleet safely and consistently. It covers start-up, printing, part removal, routine maintenance, troubleshooting and emergencies for the Kestrova KX-640 family of large-format material extrusion printers installed in Hall 3 (Nave 3) of the Villa Corundo plant.

The cooperative bought its first four printers in 2021 to make jigs, fixtures and replacement parts for its own textile machinery workshop. Demand from member workshops and outside customers grew quickly, and the fleet now produces end-use parts in engineering polymers for agricultural equipment, packaging lines and the cooperative's own looms. At the time of the first edition of this manual the fleet stood at fourteen Kestrova KX-640 printers, ten of the standard KX-640 version and four of the high-temperature KX-640HT version. Chapter 3 gives the current fleet register, which supersedes that figure.

This manual is not a replacement for the manufacturer's service documentation. Where the manufacturer's documentation and this manual differ, follow whichever is more restrictive and report the difference to the Technical Committee. Several limits in this manual are deliberately tighter than the manufacturer's ratings because of the way the cooperative uses the machines: long jobs, shared operators across three shifts and a print floor that also houses post-processing benches.

### 1.2 Who this manual is for

The manual is written for four groups of readers:

- **Operators** (authorization level O1 and O2) who load material, start and monitor jobs, remove parts and carry out Level 1 maintenance.
- **Maintenance technicians** (authorization level M2 and M3) who carry out Level 2 and Level 3 maintenance and fault recovery.
- **Shift supervisors** who allocate printers, approve unattended jobs and sign off incident reports.
- **The Health and Safety Coordinator**, who owns the safety chapter and the emergency procedures and who decides when a printer may return to service after any safety incident.

Authorization levels are described in Chapter 11. A reader who does not hold the level shown at the head of a procedure must not carry out that procedure, even under supervision, except during a recorded training session.

### 1.3 Key contacts

| Role | Name | Extension | Notes |
|---|---|---|---|
| Health and Safety Coordinator | Rosaura Benítez Ochoa | 2210 | Owns Chapters 2 and 9. Authorizes return to service after any safety incident |
| Additive Manufacturing Area lead | Inés Carbajal Ríos | 2231 | Production planning, job queue, customer priorities |
| Maintenance lead, Hall 3 | Abelardo Quintanilla Mora | 2244 | Level 3 maintenance, spare parts, service bulletins |
| Materials and quality | Dafne Ugalde Serrano | 2238 | Material approval, drying records, part inspection |
| Shift supervisors | Rota posted at the operator desk | 2200 | First point of contact on every shift |
| Kestrova field engineer (regional) | Teodoro Lindqvist | External, via maintenance lead | Warranty claims and firmware |
| Plant security and first aid desk | Gate 1 | 2100 | Staffed 24 hours |

In an emergency, call extension 2100 first. Gate 1 dispatches the first aid team and, if needed, calls the municipal fire service. Do not call the manufacturer during an emergency.

### 1.4 How this manual is organized

Each chapter begins with a short overview. Procedures are numbered by chapter (for example, Procedure 7.5 is the fifth procedure in Chapter 7). Steps within a procedure are numbered and must be carried out in order. Where a step contains a warning, the warning applies to that step and to every following step in the same procedure unless the procedure says otherwise.

Tables are numbered by chapter. Values in tables are the values in force at the date of the current edition. Changes approved after that date appear in Chapter 10 (service bulletins) and Chapter 13 (revision log). This is the cooperative's standard practice for technical manuals: the body text is reissued once a year, and changes in between are recorded at the back.

### 1.5 Signal words

This manual uses four signal words. They have the same meaning everywhere in the manual and on the labels fixed to the printers.

| Signal word | Meaning |
|---|---|
| DANGER | A hazard that will cause death or serious injury if not avoided |
| WARNING | A hazard that could cause death or serious injury if not avoided |
| CAUTION | A hazard that could cause minor or moderate injury, or damage to the printer |
| NOTE | Information that helps the reader do the job correctly. No hazard is implied |

A warning printed inside a procedure step is just as binding as a warning in Chapter 2. Several of the most important warnings in this manual appear only in the procedure where the hazard arises, because that is where the reader needs them.

### 1.6 Units and conventions

Temperatures are in degrees Celsius (°C). Lengths are in millimetres (mm) unless stated. Torques are in newton metres (N·m). Print time is measured in print hours as recorded by the printer's hour counter, which counts only time with the extruder heaters on and a job running. Calendar intervals ("weekly", "monthly") are counted from the date of the last recorded completion, not from the first day of the month.

Button names and screen messages are shown in bold, for example **PAUSE** or **CHAMBER READY**. Fault codes are shown as they appear on the printer display, for example E-214.

### 1.7 Abbreviations

| Abbreviation | Meaning |
|---|---|
| AM | Additive manufacturing |
| CF | Carbon fibre (filled material) |
| GF | Glass fibre (filled material) |
| HMI | Human machine interface (the printer touch screen) |
| HT | High temperature (printer version or material grade) |
| LOTO | Lockout and tagout |
| PPE | Personal protective equipment |
| RH | Relative humidity |
| SB | Service bulletin |
| TC | Technical Committee |
| UPS | Uninterruptible power supply |

A fuller glossary is given in Appendix A.

---

## 2. Safety

### 2.1 Overview

The KX-640 is a large machine that combines high temperatures, moving axes with significant force, mains and low voltage electrical systems, heated polymers that release fumes, and fine particles from filled materials. Most injuries in additive manufacturing come from a small number of causes: burns from hot surfaces, pinch injuries from moving axes, inhalation of fumes or particles, cuts during part removal, and electrical contact during maintenance. This chapter sets out the general rules. Specific hazards are repeated, and sometimes stated only, in the procedures where they arise.

All staff working in Hall 3 must read this chapter before their first shift and sign the reading record held by the Health and Safety Coordinator. The reading record is renewed every year and after every revision that changes a safety limit.

### 2.2 General rules for Hall 3

1. Only staff with a valid Hall 3 authorization may operate, open or maintain a printer. Visitors must be escorted and must stay behind the yellow floor line unless the escort holds level O2 or above.
2. Do not work alone on the print floor during maintenance. A second person must be within sight or hearing whenever a printer enclosure is open with power available.
3. Keep the walkways marked in green clear at all times. Spools, carts and finished parts must not be left in walkways, even briefly.
4. Food and drink are not permitted on the print floor. The rest area is outside Hall 3, beyond the air curtain.
5. Report every incident and near miss, however small, on form VS-F-07 before the end of the shift. A near miss is any event that could have caused injury or damage but did not.
6. Never defeat an interlock, a door switch or a guard. Never tape over a sensor. A printer found with a defeated interlock is removed from service immediately and the matter is reported to the Health and Safety Coordinator.
7. Do not modify printer firmware settings marked as locked. Locked settings can only be changed by the maintenance lead with the written agreement of the Technical Committee.
8. Do not use compressed air to clean yourself or your clothing.
9. Long hair must be tied back. Loose sleeves, lanyards and jewellery must not be worn when working inside an open enclosure.
10. If you are unsure whether a task is safe, stop and ask your shift supervisor.

### 2.3 Personal protective equipment

The table below lists the minimum PPE for each activity. Shift supervisors may require more. PPE is issued from the store next to the maintenance cage and must be returned or replaced when damaged.

**Table 2.1: Minimum PPE by activity**

| Activity | Eye protection | Hand protection | Respiratory protection | Other |
|---|---|---|---|---|
| Walking the print floor | Safety glasses | None | None | Safety shoes |
| Loading and unloading spools | Safety glasses | Cut resistant gloves (level B) | None | Safety shoes |
| Removing parts from a hot bed (above 40 °C) | Safety glasses | Heat resistant gloves rated 150 °C | None | Long sleeves |
| Removing parts in CF or GF materials | Safety glasses | Cut resistant gloves (level B) | Disposable FFP2 class mask | Long sleeves |
| Support removal and sanding at the bench | Safety glasses or face shield | Cut resistant gloves (level B) | Disposable FFP2 class mask; extraction on | Apron |
| Opening the hotend or nozzle area | Safety glasses | Heat resistant gloves rated 300 °C | None | Long sleeves |
| Cleaning the chamber and filters | Safety glasses | Nitrile gloves | Half mask with P3 and organic vapour cartridges | Disposable coverall |
| Changing extraction filters | Goggles | Nitrile gloves | Half mask with P3 and organic vapour cartridges | Disposable coverall |
| Electrical work behind the rear panel | Safety glasses | Insulating gloves (class 0) | None | Arc rated sleeves |

NOTE: Heat resistant gloves reduce dexterity. When a task needs fine movement, let the part or the component cool instead of removing the gloves.

Respirator cartridges are replaced every month or sooner if the wearer can smell vapour through the mask. Every wearer of a half mask must pass a fit check before each use and a fit test once a year.

### 2.4 Thermal hazards and temperature limits

The KX-640 has four heated zones: the extruder hotend, the build plate, the build chamber and the material dryer built into the side cabinet. The hotend runs between 200 °C and 420 °C depending on the material. The build plate runs up to 160 °C. All of these surfaces can cause serious burns on contact, and the hotend can ignite dust, paper, rags or residues left near it.

The build chamber is heated by two recirculating air heaters in the rear wall. A warm chamber keeps large parts from warping and helps layers bond, but chamber temperature is also the main driver of how fast the door seals, cable insulation and the plastic parts of the toolhead age. For this reason the cooperative sets its own limit on chamber temperature, lower than the manufacturer's rating.

**Cooperative limit: the maximum permitted build chamber temperature on any printer in the fleet is 85 °C.** This limit applies to the standard KX-640 and to the KX-640HT, even though the HT hardware is rated by the manufacturer for chamber temperatures up to 120 °C. The limit applies to the set point entered for a job and to the actual chamber temperature measured by the printer. If the measured chamber temperature exceeds the limit by more than 3 °C for more than two minutes, the operator must pause the job and inform the shift supervisor.

The chamber limit is configured in the locked firmware settings as a hard ceiling (parameter CH_MAX). Operators cannot enter a higher set point. Maintenance technicians must not raise CH_MAX for any reason, including testing, without the written agreement of the Technical Committee and the Health and Safety Coordinator.

**Table 2.2: Heated zones and contact hazards**

| Zone | Normal range | Manufacturer maximum | Cooperative limit | Safe to touch below |
|---|---|---|---|---|
| Hotend (KX-640) | 200 to 300 °C | 320 °C | 300 °C | 45 °C |
| Hotend (KX-640HT) | 240 to 420 °C | 450 °C | 420 °C | 45 °C |
| Build plate | 60 to 160 °C | 180 °C | 160 °C | 40 °C |
| Build chamber | Ambient to 85 °C | 90 °C (KX-640), 120 °C (KX-640HT) | 85 °C | 40 °C |
| Side cabinet dryer | 50 to 90 °C | 100 °C | 90 °C | 40 °C |

WARNING: After a long job the chamber walls, the gantry and the inside of the door stay hot for a long time after the display shows the chamber has cooled, because the display reports air temperature. Wear heat resistant gloves when reaching into a chamber that has run above 60 °C in the last hour.

CAUTION: Do not open the chamber door while a heated chamber job is printing, except through the pause procedure in Chapter 6. A sudden draught can crack a part and, in filled materials, can release a burst of particles from the chamber.

### 2.5 Moving parts

The gantry moves at up to 500 mm/s and the build plate moves down along the Z axis under the force of two lead screws driven by a geared motor. A hand caught between the plate and the frame, or between the toolhead and a part, can be crushed. The door interlock stops axis motion when the door is opened, but the Z axis can still drift down under its own weight if the brake has been released for maintenance.

1. Never reach into the chamber while the printer is in any state other than **IDLE**, **PAUSED** or **MAINTENANCE**.
2. Never jog the axes with the door open unless the procedure you are following tells you to, and then only at the reduced jog speed.
3. Before working under the build plate, lower it fully onto the mechanical stops or block it with the two red support bars stored inside the left cabinet door.

### 2.6 Fumes, particles and prohibited materials

Heating thermoplastics releases volatile organic compounds and ultrafine particles. The quantity depends on the material and the temperature. Filled materials (CF and GF) also release fibre fragments when parts are cut, sanded or broken. Each printer has an enclosed chamber with an internal carbon and particle filter, and every printer is connected to the Hall 3 local exhaust system through a flexible duct on the rear panel.

Rules for fumes and particles:

1. The local exhaust must be running whenever any printer in Hall 3 has its hotend above 150 °C. The exhaust status light above the operator desk must show green.
2. If the exhaust status light shows amber or red, do not start any new job. Jobs already running may continue for up to 30 minutes while maintenance investigates. After 30 minutes, pause all running jobs.
3. Do not open the chamber door during printing except as described in Chapter 6.
4. Sand and cut filled materials only at the downdraught benches.

**Prohibited materials.** The following materials must never be loaded, dried or printed on any printer in the fleet, whatever the job and whoever asks for it:

- **PVC and any filament containing polyvinyl chloride**, including blends sold as "flexible PVC" or "PVC alloy". When overheated PVC releases hydrogen chloride, which is corrosive to people and to the printer's metal parts, and the internal filter does not capture it.
- Any filament containing metal powder above 10 % by weight.
- Any material without a safety data sheet held by Materials and Quality.
- Any material supplied by a customer, unless it has been tested and approved under Section 5.2.

A spool of a prohibited material found in Hall 3 must be bagged, labelled and taken to the Materials and Quality office. Report it on form VS-F-07.

### 2.7 Fire hazards and the chamber suppression system

Printers can catch fire. The most common causes are a hotend heater that keeps heating after its sensor has failed (thermal runaway), a part that detaches and wraps around the hotend, and dust or residues ignited by the hotend or the chamber heaters. The KX-640 firmware stops the heaters when it detects thermal runaway, but no firmware check is perfect.

Every printer in Hall 3 is fitted with an automatic chamber suppression system installed by the cooperative. The system floods the closed chamber with **nitrogen** from a cylinder bank behind the maintenance cage when either of two flame detectors inside the chamber triggers, or when an operator presses the yellow **SUPPRESS** button on the side of the printer. Nitrogen puts out a fire by displacing oxygen. It leaves no residue, which protects parts and electronics, but it means the air inside a chamber that has just been flooded cannot support breathing.

When the system discharges:

- The printer cuts power to all heaters and stops all motion.
- The chamber door locks for a fixed period. The lock is released by a timer, not by the operator.
- The beacon above the printer flashes blue and the Hall 3 alarm panel shows the printer number.
- Gate 1 is alerted automatically.

The full recovery procedure after a discharge is Procedure 8.9. Emergency actions are in Chapter 9.

Hand held extinguishers (CO2, 5 kg) are mounted at each end of every printer row. They are for fires outside the chamber, for example a burning cart or a smouldering spool. Do not use water on an electrical fire.

### 2.8 Electrical hazards

Each KX-640 is supplied at 220 V three phase from the Hall 3 distribution board through its own isolator on the wall behind the printer. Inside the printer, a power supply converts mains to 24 V for the motors and logic and to 48 V for the hotend and chamber heater controllers. The cooperative has also fitted each printer with a small UPS module so that a short power cut does not ruin a long job; the UPS keeps the controller and some heater circuits alive for a few minutes. Chapter 3 describes this module.

1. Only staff with level M3 may remove the rear electrical panel.
2. Before removing any panel, carry out the lockout procedure in Section 2.9.
3. Treat every conductor as live until you have tested it with an approved voltage tester.
4. Never bypass the main isolator or the door interlock to diagnose a fault with the printer powered.

### 2.9 Lockout and tagout (summary)

The full lockout procedure is Procedure 7.1. In summary:

1. Inform the shift supervisor and record the lockout in the Hall 3 lockout log.
2. Stop the job and wait for the printer to reach **IDLE**.
3. Switch off the main switch on the front panel.
4. Switch off and padlock the wall isolator behind the printer with your personal red padlock. Attach your personal tag.
5. Close the nitrogen supply valve for that printer and attach a tag to it.
6. Try to start the printer from the front panel to confirm that it does not power up.

CAUTION: A printer that does not power up from the front panel may still have parts of its circuitry energized. See Chapter 3 and the relevant maintenance procedure before touching any heated component.

Only the person who applied a padlock may remove it. If that person has left the plant, the padlock may only be removed by the maintenance lead in the presence of the Health and Safety Coordinator, and the removal must be recorded.

### 2.10 Manual handling

Full 5 kg spools, build plates (about 14 kg for the KX-640, 16 kg for the KX-640HT) and large printed parts are heavy and awkward. Use the plate trolley to move build plates. Two people must lift any part heavier than 20 kg or longer than 1 m. Store spools on racks between knee and shoulder height.

### 2.11 Incidents and return to service

Any of the following is a safety incident:

- a fire or smoke inside or outside a chamber, including any discharge of the suppression system;
- a burn, cut, crush or inhalation injury, however minor;
- an electrical shock or a tingle;
- the discovery of a defeated interlock or guard;
- a measured chamber temperature above the cooperative limit for longer than the time allowed in Section 2.4;
- loading or printing a prohibited material.

After a safety incident the printer involved is tagged **OUT OF SERVICE: SAFETY**. It may not be used again until the Health and Safety Coordinator has reviewed the incident report and signed the return to service section of form VS-F-07. The maintenance lead or a shift supervisor cannot sign in her place. If the Coordinator is absent for more than two working days, the cooperative's general manager names a deputy in writing.

Incident reports are numbered IR-year-number (for example IR-2026-004) and are reviewed at the monthly Technical Committee meeting. Lessons from incidents are fed back into this manual through the revision log in Chapter 13.

---

## 3. Fleet description and specifications

### 3.1 Fleet register

The fleet was bought in four batches between 2021 and 2024. Printers are numbered KX-01 to KX-14 in order of installation. Numbers are never reused: a printer that leaves the fleet keeps its number in the register with its status shown as retired.

Two printers have left the fleet since the previous edition of this manual. KX-07 was retired in March 2026 after its frame was bent when a material pallet was dropped against it during unloading; the manufacturer judged the frame not repairable. KX-11 was retired in May 2026 after controller damage caused by the electrical fault investigated in incident report IR-2026-004; the repair quote exceeded the residual value of the machine. Usable parts from both printers have been moved to the spares stock in the maintenance cage.

**The active fleet is therefore twelve printers: nine KX-640 and three KX-640HT.** Planning, staffing ratios and the maintenance calendar in this edition are based on twelve printers.

**Table 3.1: Fleet register**

| Unit | Version | Serial number | Installed | Row and bay | Status | Main use |
|---|---|---|---|---|---|---|
| KX-01 | KX-640 | K640-21-00318 | Apr 2021 | A1 | Active | Jigs and fixtures |
| KX-02 | KX-640 | K640-21-00319 | Apr 2021 | A2 | Active | Jigs and fixtures |
| KX-03 | KX-640 | K640-21-00342 | May 2021 | A3 | Active | Loom spare parts |
| KX-04 | KX-640 | K640-21-00343 | May 2021 | A4 | Active | Loom spare parts |
| KX-05 | KX-640HT | K64H-22-00051 | Feb 2022 | B1 | Active | High temperature customer parts |
| KX-06 | KX-640 | K640-22-00611 | Feb 2022 | B2 | Active | Packaging line parts |
| KX-07 | KX-640 | K640-22-00612 | Feb 2022 | B3 | Retired (Mar 2026) | (frame damage) |
| KX-08 | KX-640 | K640-22-00640 | Mar 2022 | B4 | Active | Agricultural parts, CF |
| KX-09 | KX-640HT | K64H-23-00117 | Jan 2023 | C1 | Active | High temperature customer parts |
| KX-10 | KX-640 | K640-23-00902 | Jan 2023 | C2 | Active | Agricultural parts, CF |
| KX-11 | KX-640HT | K64H-23-00118 | Jan 2023 | C3 | Retired (May 2026) | (controller damage, IR-2026-004) |
| KX-12 | KX-640 | K640-24-01277 | Jun 2024 | C4 | Active | Prototypes and training |
| KX-13 | KX-640HT | K64H-24-00203 | Jun 2024 | D1 | Active | High temperature customer parts |
| KX-14 | KX-640 | K640-24-01290 | Jun 2024 | D2 | Active | Packaging line parts, GF |

Bays B3 and C3 are currently empty. They must not be used to store pallets or spools, because they keep the access routes to rows B and C clear for the nitrogen supply lines.

### 3.2 General description

The Kestrova KX-640 is a large-format material extrusion printer. A single extruder deposits a molten thermoplastic bead, layer by layer, onto a heated build plate inside a closed, heated chamber. The main assemblies are:

- **Frame and enclosure.** A welded steel frame with insulated double wall panels and a front door with a laminated glass window. The door has two interlock switches and an electromagnetic lock.
- **Motion system.** A gantry on linear rails moves the toolhead in X and Y. The build plate moves in Z on four guide rods and two lead screws driven through a toothed belt by a single motor with a brake.
- **Toolhead.** A direct drive extruder, a hotend with a replaceable nozzle, a part cooling fan and a contact probe for plate levelling. On the KX-640HT the hotend has a longer heat break and a water cooled upper section.
- **Build plate.** An aluminium tooling plate with a removable spring steel sheet held by vacuum. The sheet carries the print surface.
- **Chamber heating.** Two air heaters with fans in the rear wall, controlled from the chamber temperature sensor at mid height.
- **Side cabinet.** A dryer that holds two spools and feeds material through a sealed tube to the extruder.
- **Controller.** The main controller board, the motor drivers and the heater controllers sit behind the rear electrical panel. The operator uses the 12 inch touch screen (HMI) on the front.
- **Filtration.** An internal carbon and particle filter that recirculates chamber air, plus the external connection to the Hall 3 exhaust.
- **Additions by the cooperative.** The nitrogen suppression system (Section 2.7), a UPS module (Section 3.5) and a network camera inside the chamber.

### 3.3 Technical specifications

**Table 3.2: Main specifications**

| Specification | KX-640 | KX-640HT |
|---|---|---|
| Build volume (X × Y × Z) | 640 × 500 × 600 mm | 640 × 500 × 600 mm |
| Layer height | 0.1 to 0.6 mm | 0.1 to 0.6 mm |
| Nozzle sizes stocked | 0.4, 0.6, 0.8, 1.0 mm | 0.4, 0.6, 0.8 mm |
| Maximum hotend temperature (manufacturer) | 320 °C | 450 °C |
| Maximum build plate temperature (manufacturer) | 180 °C | 180 °C |
| Maximum chamber temperature (manufacturer) | 90 °C | 120 °C |
| Maximum chamber temperature (cooperative limit, Section 2.4) | 85 °C | 85 °C |
| Maximum travel speed | 500 mm/s | 500 mm/s |
| Positioning repeatability | ± 0.02 mm | ± 0.02 mm |
| Filament diameter | 1.75 mm | 1.75 mm |
| Supply | 220 V, three phase, 32 A | 220 V, three phase, 32 A |
| Typical power while printing | 2.8 kW | 3.9 kW |
| Peak power during heat up | 6.5 kW | 8.2 kW |
| Weight without spools | 410 kg | 455 kg |
| Footprint (W × D) | 1,350 × 1,180 mm | 1,350 × 1,180 mm |
| Noise at 1 m | 62 dB(A) | 64 dB(A) |
| Firmware | KOS 3.8 | KOS 3.8 |

NOTE: The usable build height on the KX-640HT is reduced by about 15 mm when the high temperature print sheet is fitted, because the sheet is thicker.

### 3.4 Control panel and printer states

The front of the printer carries the touch screen, the main switch, a red emergency stop button and a green **START** button. The yellow **SUPPRESS** button is on the right side panel, under a hinged cover.

The printer is always in one of the following states, shown at the top of the screen:

| State | Meaning | Door |
|---|---|---|
| OFF | Main switch off | Unlocked |
| BOOTING | Controller starting | Locked |
| IDLE | Ready, no job loaded | Unlocked |
| HEATING | Heating plate, chamber and hotend before a job | Locked |
| PRINTING | Job running | Locked |
| PAUSED | Job paused by operator or by a sensor | Unlocked after the pause sequence |
| COOLING | Job ended, chamber cooling to the release temperature | Locked |
| MAINTENANCE | Maintenance menu open, axes at reduced speed | Unlocked |
| FAULT | A fault has stopped the job | Depends on fault |
| SUPPRESSED | Suppression system has discharged | Locked by timer |

### 3.5 Cooperative additions: UPS module and camera

Power cuts in Villa Corundo are short but frequent during the rainy season. Losing a 60 hour job in its last hours is expensive, so in 2023 the cooperative fitted each printer with a UPS module mounted inside the left cabinet. The module keeps the controller, the hotend heater controller and the build plate heater controller supplied for up to eight minutes after a mains failure, long enough for the plant generator to start and take the load. Chamber heaters are not supplied by the UPS.

The module charges from the printer's own supply and connects to the controller through a harness that runs behind the rear panel. It has a green status lamp visible through a slot in the cabinet door. The UPS module is not part of the manufacturer's design and is not covered by the manufacturer's documentation. Its maintenance is described in Chapter 7.

The chamber camera streams to the Hall 3 monitoring screen and to the job queue software. It records the last two hours of every job, which is used when investigating failures.

### 3.6 Labels on the printer

The following labels are fixed to every printer. Missing or unreadable labels must be reported to maintenance and replaced from the label kit in the maintenance cage.

| Location | Label |
|---|---|
| Front door, above the window | Hot surfaces inside; wait for door release |
| Toolhead covers | Hot surface; wear heat resistant gloves |
| Left cabinet door | UPS module inside; circuits remain live after isolation |
| Rear electrical panel | Electrical hazard; level M3 only |
| Right side panel, under SUPPRESS cover | Chamber suppression; nitrogen; do not open door after discharge until instructed |
| Behind printer, nitrogen valve | Nitrogen supply valve; close and tag for lockout |
| Gantry covers | Moving parts; pinch hazard |

---

## 4. Facility and installation requirements

### 4.1 Hall 3 layout

Hall 3 is a single storey building of about 1,100 m² on the east side of the Villa Corundo plant. The print floor occupies the north half, with four rows of printers (A to D) running east to west. The south half holds the post-processing benches, the material store with its dehumidified room, the maintenance cage and the operator desk. An air curtain separates the print floor from the corridor that leads to the rest area and to Gate 1.

**Table 4.1: Hall 3 zones**

| Zone | Use | Access |
|---|---|---|
| Print floor, rows A to D | Printers | O1 and above, escorted visitors |
| Post-processing benches | Support removal, sanding, inspection | O1 and above |
| Material store and dry room | Spools, dryers, safety data sheets | O1 and above; customer materials Materials and Quality only |
| Maintenance cage | Spares, tools, LOTO station, nitrogen cylinder bank | M2 and above |
| Operator desk | Job queue, monitoring screen, binders | All Hall 3 staff |

### 4.2 Power

Each printer has its own isolator and a 40 A circuit breaker on the Hall 3 distribution board. The plant generator (650 kVA) supplies Hall 3 within about 40 seconds of a mains failure. Do not plug any other equipment into a printer's service socket except the tools listed in the maintenance procedures.

### 4.3 Ventilation and exhaust

The Hall 3 exhaust system draws air from each printer through a flexible duct to a central fan and filter unit on the roof. The design flow is 250 m³/h per printer. The general ventilation of Hall 3 provides at least six air changes per hour. Exhaust status is shown on the light above the operator desk and on the building management screen.

| Light | Meaning | Action |
|---|---|---|
| Green | Flow within limits | None |
| Amber | Flow below 80 % of design at one or more printers | No new jobs; call maintenance |
| Red | Exhaust fan stopped or flow below 50 % | No new jobs; pause running jobs after 30 minutes; call maintenance |

### 4.4 Floor, environment and network

Printers stand on levelling feet on a sealed concrete floor. The floor must be swept daily and mopped weekly; dust on the floor is drawn into the printers. Room temperature in Hall 3 is held between 18 °C and 28 °C and relative humidity below 60 %.

Printers connect to the cooperative's production network through a dedicated switch in each row. They are not connected to the internet. Firmware updates are installed only by the maintenance lead from files supplied by the manufacturer and checked by the cooperative's IT team.

### 4.5 Lighting, noise and housekeeping

General lighting on the print floor is at least 500 lux at bench height, with task lights at the removal benches and in the maintenance cage. Report failed lamps to the building team; poor light near a printer makes first layer checks unreliable.

Noise from a full row of printers with the exhaust running is about 70 dB(A) at the operator desk. Hearing protection is not required in normal operation, but it is available at the PPE store and must be worn when the plant's noise survey flags an area during a test.

Housekeeping is part of every shift. The last operator on each row at the end of a shift checks that spools are back on the racks, waste bins are not overflowing and the walkways are clear. A monthly housekeeping inspection by the supervisor of the first shift is recorded on the back of the shift log.

### 4.6 Moving or reinstalling a printer

Printers are moved only by the maintenance team with the plant's pallet jack and a second person. Before a printer is moved, the nitrogen line is disconnected and capped by an M3 technician, the UPS module is switched off and its battery disconnected, and the axes are locked with the transport brackets kept in the maintenance cage. After a move, the printer must be levelled, reconnected to the exhaust and the nitrogen line, and pass the commissioning checks on form VS-F-12 before it prints again.

---

## 5. Materials

### 5.1 Approved materials

Only materials listed in Table 5.1 may be printed in Hall 3. The table gives starting settings. Job specific settings are stored in the job queue profiles maintained by Materials and Quality and must not be changed by operators.

**Table 5.1: Approved materials and starting settings**

| Code | Material | Printer | Nozzle (°C) | Plate (°C) | Chamber (°C) | Drying before use | Notes |
|---|---|---|---|---|---|---|---|
| M-PETG | PETG | KX-640, KX-640HT | 235 to 250 | 70 to 80 | Ambient to 40 | 4 h at 65 °C | General fixtures |
| M-ABS | ABS | KX-640, KX-640HT | 240 to 255 | 100 to 110 | 60 to 70 | 4 h at 70 °C | Exhaust must be green |
| M-ASA | ASA | KX-640, KX-640HT | 245 to 260 | 100 to 110 | 60 to 70 | 4 h at 70 °C | Outdoor parts |
| M-PA12 | Nylon 12 | KX-640, KX-640HT | 255 to 270 | 90 to 100 | 50 to 60 | 8 h at 80 °C | Hygroscopic |
| M-PACF | Nylon 6, 20 % carbon fibre | KX-640, KX-640HT | 270 to 290 | 90 to 110 | 60 to 70 | 8 h at 80 °C | Hardened nozzle only |
| M-PC | Polycarbonate | KX-640, KX-640HT | 270 to 295 | 110 to 120 | 70 to 80 | 6 h at 85 °C | Prone to warping |
| M-PPGF | Polypropylene, 30 % glass fibre | KX-640, KX-640HT | 240 to 260 | 85 to 95 | 40 to 50 | 4 h at 70 °C | Special print sheet |
| M-TPU | TPU, shore 95A | KX-640 only | 225 to 240 | 40 to 50 | Ambient | 6 h at 50 °C | Slow speeds |
| M-PK | Aliphatic polyketone | KX-640HT only | 250 to 265 | 100 to 110 | 70 to 80 | 6 h at 80 °C | Chemical resistant parts |
| M-PEIA | PEI blend, aerospace grade | KX-640HT only | 380 to 400 | 150 to 160 | 80 to 85 | 6 h at 90 °C | Customer parts only |
| M-PPSU | PPSU blend | KX-640HT only | 390 to 410 | 150 to 160 | 80 to 85 | 6 h at 90 °C | Customer parts only |

NOTE: Some high temperature materials print better above the cooperative's chamber limit. The cooperative has accepted the lower quality and longer print times that result. Never raise a chamber set point to improve the result of a job.

CAUTION: Filled materials (M-PACF, M-PPGF) wear brass nozzles in a few hours. Use only hardened steel or ruby tipped nozzles with these materials. A worn nozzle produces under extrusion that looks like a moisture problem.

### 5.2 Approval of new or customer materials

A material not listed in Table 5.1 may be printed only after Materials and Quality has:

1. obtained and reviewed the safety data sheet;
2. confirmed that the material contains nothing on the prohibited list in Section 2.6;
3. run a test print on KX-12 (the training and prototype printer) with the exhaust monitored;
4. issued a material profile and added the material to Table 5.1 through the revision log.

Customers sometimes send filament together with their order. Customer filament is received by Materials and Quality only. It must never go directly to the print floor.

### 5.3 Storage

Spools are stored in their sealed bags with desiccant in the dry room, where relative humidity is held below 30 %. Opened spools that are not in a printer go back to the dry room in a resealable bag with fresh desiccant. Every spool carries a label with the material code, the lot number, the date it was opened and the hours it has spent in a dryer.

Nylon based materials (M-PA12, M-PACF) absorb moisture within hours in open air. If a nylon spool has been out of the dryer or the dry room for more than two hours, dry it again before use.

### 5.4 Drying

Each printer's side cabinet dryer holds two spools. Larger batches are dried in the two standalone dryers in the dry room. Drying times and temperatures are given in Table 5.1. Record every drying cycle on the spool label and in the dryer log.

CAUTION: Do not dry a spool above the temperature given in Table 5.1. Overheated spools soften and the filament fuses to itself on the reel, which causes feed failures many hours into a job.

### 5.5 Material waste

Purge lines, failed prints and support material are sorted into the labelled bins at the end of each row: one for unfilled materials, one for filled materials, one for high temperature materials. Filled material waste is bagged before it goes in the bin to keep fibre dust down. Empty spools are returned to the store for reuse by the cooperative's injection moulding area.

### 5.6 Post-processing and annealing

Some parts need work after printing: support removal, sanding, threaded inserts and, for certain materials, annealing. These tasks take place at the post-processing benches in the south half of Hall 3.

1. **Support removal.** Use the flush cutters and the support picks from the bench drawer. Hold the part in the bench vice with soft jaws. For filled materials, work under the downdraught and wear the PPE in Table 2.1.
2. **Sanding.** Only at the downdraught benches. Start with 120 grit and finish with 400 grit. Never sand filled materials dry by hand without extraction.
3. **Threaded inserts.** Fit brass inserts with the insert press and its temperature controlled tip. Set the tip to the value on the job card.
4. **Annealing.** M-PA12 and M-PACF parts for agricultural customers are annealed in the bench oven to improve their dimensional stability. Load parts on the perforated trays, set the oven program from the job card and let the oven cool to below 50 °C before opening. Never anneal parts in a printer chamber.

**Table 5.2: Post-processing checks before dispatch**

| Check | Who | Record |
|---|---|---|
| Visual inspection against the job card | Operator | Tablero |
| Dimensional check of critical features | Materials and Quality | Inspection sheet |
| Weight check against the slicer estimate (within 5 %) | Operator | Tablero |
| Annealing record, where required | Operator | Oven log |
| Labelling and bagging | Operator | Dispatch list |

---

## 6. Daily operation

### 6.1 Overview of a shift

Hall 3 works three shifts. Each shift has one supervisor and between two and four operators, depending on the number of jobs. A normal shift follows this order:

1. Handover from the previous shift (15 minutes, at the operator desk).
2. Start of shift checks on every active printer (Procedure 6.1).
3. Job allocation from the queue.
4. Material loading, job start and first layer check on each new job.
5. Monitoring rounds every 60 minutes.
6. Part removal and preparation of printers for the next job.
7. End of shift records and handover.

Staffing must allow one operator for every four printers that are printing. When fewer operators are available, the supervisor holds jobs in the queue rather than run printers without the required rounds.

### 6.2 Procedure 6.1: Start of shift checks

Authorization: O1

Time required: about 5 minutes per printer

1. Read the handover notes for the printer in the shift log.
2. Check that the exhaust status light above the operator desk is green.
3. Check the printer display for any message or fault code from the previous shift.
4. Check the nitrogen pressure gauge on the side panel. The needle must be in the green sector. If it is not, inform the supervisor; the printer may not start a new job until maintenance has checked the supply.
5. Check that the UPS status lamp in the left cabinet door is green.
6. Look through the window: the chamber should be free of loose debris, purge lines and tools.
7. Check the floor around the printer for spools, tools or spilled pellets.
8. Check that the emergency stop button is pulled out and that the **SUPPRESS** cover is closed and sealed.
9. Record the result on the start of shift checklist (form VS-F-02).

If any check fails, mark the printer **HOLD** in the queue and inform the supervisor.

### 6.3 Job submission and the queue

All jobs come through the cooperative's job queue software, Tablero. A job in Tablero contains the sliced print file, the material profile, the printer type and an estimate of print time. Inés Carbajal Ríos and the Additive Manufacturing Area team release jobs to the queue after the customer's order is confirmed. Operators do not slice files themselves except for internal fixtures on KX-12.

Jobs are allocated to printers by the supervisor. Tablero refuses to send a job requiring a KX-640HT to a standard printer and refuses a job whose chamber set point is above the cooperative limit.

### 6.4 Procedure 6.2: Loading and changing material

Authorization: O1

1. Confirm in Tablero which material the next job needs.
2. Collect a dried spool of that material from the dry room. Check the label: the drying date must be within the last 24 hours for nylon based materials and within the last 72 hours for others.
3. On the printer screen, select **MATERIAL > UNLOAD**. The hotend heats to the unload temperature of the current material.
4. When the screen shows **UNLOAD COMPLETE**, open the side cabinet and remove the old spool. Seal it in a bag with desiccant and label it.
5. Fit the new spool on the dryer spindle with the filament leaving from the top of the reel.
6. Feed the filament end into the feed tube until the sensor lamp turns green.
7. Close the cabinet. Select **MATERIAL > LOAD** and choose the material code.
8. Wait for the hotend to heat and for the extruder to pull the filament through.
9. When the screen asks, purge until the material leaving the nozzle is a clean, even colour with no bubbles. For a change between unfilled and filled material, purge at least 150 mm.
10. Remove the purge line with tweezers and drop it in the correct waste bin.
11. Record the change in the printer log.

CAUTION: The purge strand leaves the nozzle at full printing temperature. Do not touch it with your fingers, even with gloves, until it has cooled for at least 30 seconds.

NOTE: If the extruder clicks or the screen shows E-131 (feed obstruction) during loading, see Procedure 8.3.

### 6.5 Procedure 6.3: Preparing the build plate

Authorization: O1

1. Check that the plate temperature is below 40 °C. If it is not, wait.
2. Lift the spring steel sheet off the plate using the two tabs.
3. Inspect the print surface. Replace the sheet if the surface is scratched through, lifting at the edges or worn smooth in the area of the next print.
4. Clean the surface with isopropyl alcohol and a lint free cloth. Let it dry.
5. For M-PA12, M-PACF and M-PPGF, apply the adhesive specified in the material profile in a thin even layer.
6. Place the sheet on the plate against the rear pins. Select **PLATE > VACUUM ON** and confirm that the screen shows **SHEET HELD**.

### 6.6 Procedure 6.4: Starting a job

Authorization: O1 (O2 for jobs longer than 24 hours)

1. In Tablero, select the job allocated to the printer and press **SEND**.
2. On the printer screen, check that the job name, material code, nozzle size and printer type match the job card.
3. Check that the nozzle fitted matches the job. The current nozzle is shown under **TOOLHEAD > NOZZLE**. If it does not match, change it following Procedure 7.5 (maintenance) or ask for a printer that already has the right nozzle.
4. Close the door. Press **START**. The printer enters **HEATING**.
5. Heating takes between 10 and 50 minutes depending on the chamber set point. The printer probes the plate automatically once the plate is at temperature.
6. Watch the first layer through the window (Procedure 6.5).

### 6.7 Procedure 6.5: First layer check

The first layer decides most failures. Stay at the printer until the first layer is complete.

1. The bead should be flat and slightly pressed into the surface, with adjacent lines touching without gaps or ridges.
2. If the lines are round and lift at corners, the nozzle is too high. Pause and use **Z OFFSET** to lower by 0.02 mm steps.
3. If the lines are transparent, thin or rough, the nozzle is too low. Raise by 0.02 mm steps.
4. If the material does not stick at all, stop the job, clean the sheet again and restart.
5. Record the final Z offset in the printer log so that the next shift can see it.

### 6.8 Monitoring rounds

During each round the operator checks every printing printer through the window and on the screen:

- the part is attached to the plate and has no visible warping;
- there is no stringing, blob or debris near the hotend;
- the chamber temperature shown is within 3 °C of the set point;
- the remaining material in the cabinet is enough to finish the job (the screen shows an estimate);
- there is no unusual noise, smell or smoke.

Record each round in the shift log. If a round is missed, record why.

### 6.9 Unattended operation

Many jobs run for longer than a shift and some run overnight with reduced staffing on the third shift. "Unattended" in this manual means a printing printer whose monitoring rounds are more than 60 minutes apart, or a printer that is printing while no operator is on the print floor.

Unattended operation is allowed only when all of the following are true:

1. The shift supervisor has approved the job for unattended running in Tablero.
2. The first layer and the first 30 minutes of printing were watched by an operator.
3. The chamber set point does not exceed the cooperative limit in Section 2.4. Tablero checks this, but the supervisor must confirm it on the approval screen.
4. The nitrogen pressure gauge is in the green sector and the UPS lamp is green.
5. The exhaust status light is green.
6. The chamber camera is streaming to the monitoring screen and to Gate 1.
7. The material in the cabinet is enough for the whole job plus 10 %.
8. The job is not a first article (the first print of a new part design) and not a job in M-PEIA or M-PPSU.

Gate 1 watches the monitoring screen during unattended periods and calls the on-call technician if a printer shows a fault or a suppression alarm.

### 6.10 Procedure 6.6: Pausing a job and opening the door

Authorization: O1

1. Press **PAUSE** on the screen. The toolhead moves to the parking position at the rear left and the hotend drops to standby temperature.
2. Wait for the screen to show **PAUSED. DOOR RELEASE AVAILABLE**. Chamber heaters stay on.
3. Put on the PPE required by Table 2.1 for the task.
4. Press **DOOR RELEASE** and open the door slowly, no more than a hand's width at first, to let warm air escape.
5. Carry out the task (for example, remove a purge blob or check the part edge). Keep the door open for no longer than 2 minutes.
6. Close the door. Wait until the chamber temperature is back within 3 °C of the set point.
7. Press **RESUME**.

CAUTION: Opening the door of a printer running a filled material releases fibre fragments. Wear the respiratory protection given in Table 2.1.

### 6.11 Procedure 6.7: End of job and part removal

Authorization: O1

1. When the job ends, the printer enters **COOLING** and the door stays locked until the chamber has reached the release temperature set in the material profile (usually 40 °C to 50 °C).
2. When the screen shows **COOLED. DOOR RELEASE AVAILABLE**, open the door.
3. Turn off the vacuum with **PLATE > VACUUM OFF**.
4. Lift the spring steel sheet out with the part on it and carry it to the removal bench using the sheet handles. For sheets with parts heavier than 8 kg, use the plate trolley.
5. Flex the sheet gently to release the part. Do not use knives or chisels on the print surface. If the part will not release, put the sheet in the freezer cabinet for 10 minutes and try again.
6. Inspect the part for obvious defects and record the result in Tablero.
7. Clean the sheet and return it to the printer or to the sheet rack.
8. Remove any debris from the chamber with the soft brush and the vacuum cleaner marked "Hall 3, chamber only".

WARNING: The edges of large printed parts in filled materials can be sharp. Wear cut resistant gloves for steps 4 to 6.

### 6.12 End of shift

At the end of each shift the supervisor and operators:

1. complete the shift log for every printer, including faults, material changes and Z offsets;
2. record unfinished jobs and the estimated remaining time;
3. list any printer on **HOLD** or **OUT OF SERVICE** and the reason;
4. return tools and PPE;
5. hand over in person to the incoming supervisor.

Handover in person is required. A written log alone is not a handover.

### 6.13 First article jobs

The first print of a new part design (a first article) is watched by an operator for its whole length, or, if it runs longer than a shift, by successive operators who are told at handover that the job is a first article. Tablero marks first articles with a blue flag.

1. Before starting, the operator and Materials and Quality review the job card together: material, orientation, supports, critical dimensions and any customer notes.
2. The operator photographs the first layer, the part at about half height and the finished part. Photos are attached to the job in Tablero.
3. After removal, Materials and Quality measures every critical dimension and records the result.
4. The design is released for production only when the first article has passed inspection and the customer, where required, has accepted it.

A first article that fails is not reprinted until the cause has been found. Repeating a failed first article without a change rarely gives a different result and wastes material and printer time.

---

## 7. Maintenance

### 7.1 Maintenance levels

Maintenance on the fleet is divided into three levels:

| Level | Who may carry it out | Typical tasks |
|---|---|---|
| Level 1 | Operators (O1 and above) | Daily cleaning, sheet care, nozzle wipe, visual checks |
| Level 2 | Maintenance technicians (M2 and above) | Nozzle and hotend replacement, filter changes, belt tension, lubrication, plate levelling, UPS checks |
| Level 3 | Maintenance technicians with level M3 who also hold a current Kestrova T3 service card | Work behind the rear electrical panel, controller and driver replacement, heater controller replacement, firmware, motion system rebuild, nitrogen line work |

Level 3 work on a printer still under warranty must be agreed in advance with the Kestrova field engineer. Since 2025 all printers except KX-12, KX-13 and KX-14 are out of warranty.

The cooperative currently has three technicians who hold the Kestrova T3 service card. The maintenance lead keeps the list and the expiry dates of each card. A technician whose card has expired may continue to work at Level 2 until it is renewed.

### 7.2 Maintenance schedule

The schedule below is the cooperative's routine programme. Intervals in print hours are counted from the printer's hour counter. Where both a print hour and a calendar interval are given, the task is due at whichever comes first. Tablero raises a maintenance task automatically when a print hour interval is reached and blocks new jobs on that printer if the task is overdue by more than 10 %.

**Table 7.1: Routine maintenance schedule**

| Task | Level | Interval | Procedure no. |
|---|---|---|---|
| Wipe nozzle, remove debris from chamber | 1 | Every job | 6.7 |
| Clean and inspect print sheet | 1 | Every job | 6.3 |
| Check nitrogen pressure and UPS lamp | 1 | Every shift | 6.1 |
| Clean door window and door seal | 1 | Weekly | 7.2 |
| Clean side cabinet dryer and feed tube | 1 | Weekly | 7.2 |
| Inspect nozzle, replace if worn | 2 | 200 print hours (filled materials: 100) | 7.4 |
| Replace internal particle prefilter | 2 | 250 print hours or monthly | 7.3 |
| Replace internal carbon filter | 2 | 750 print hours or quarterly | 7.3 |
| Check X and Y belt tension | 2 | 250 print hours | 7.6 |
| Clean and lubricate X and Y linear rails | 2 | 500 print hours | 7.6 |
| Inspect and lubricate Z axis lead screws and nuts | 2 | 500 print hours | 7.7 |
| Check Z guide rods and bushings for play | 2 | 1,000 print hours | 7.7 |
| Plate levelling calibration | 2 | 500 print hours or after any plate removal | 7.8 |
| Inspect door seal and gasket for hardening | 2 | Quarterly | 7.2 |
| UPS module battery test | 2 | Quarterly | 7.9 |
| Replace hotend heater cartridge and thermistor | 2 | 2,000 print hours | 7.5 |
| Inspect chamber heater fans and elements | 3 | 2,000 print hours or yearly | Kestrova service manual |
| Check motor driver and controller connections | 3 | Yearly | Kestrova service manual |
| Nitrogen suppression system functional test | 3 | Every six months, with the cooperative's fire contractor | 7.10 |
| Replace UPS module battery | 2 | Every two years or on failed test | 7.9 |

NOTE: The intervals in Table 7.1 may be changed by service bulletins issued after this edition. Check Chapter 10 before planning maintenance.

### 7.3 Procedure 7.1: Lockout and tagout (full)

Authorization: M2 (O2 may carry out steps 1 to 4 for Level 1 tasks inside the chamber)

1. Inform the shift supervisor. Record in the Hall 3 lockout log: printer number, your name, the time and the reason.
2. If a job is running, stop it from the screen and confirm the stop. Wait for **IDLE**. If the printer is in **COOLING**, wait for the cooling sequence to finish.
3. Select **MAINTENANCE > PARK ALL**. The toolhead moves to the front and the plate moves to its lowest position.
4. Switch off the main switch on the front panel.
5. Go behind the printer. Switch off the wall isolator and fit your personal red padlock and tag.
6. Close the nitrogen supply valve for the printer (quarter turn ball valve with a yellow handle, behind the printer at knee height). Fit a tag.
7. Return to the front panel and press the main switch to confirm that the screen does not light.
8. If your task involves the hotend, the plate heater or anything behind the rear panel, follow the additional steps in the procedure for that task. The steps above do not on their own make every circuit dead.

To remove lockout: reverse the steps, open the nitrogen valve before restoring power, and record the time in the lockout log. Check that the nitrogen gauge is in the green sector before any job is started.

### 7.4 Procedure 7.2: Weekly cleaning of door, seals and dryer

Authorization: O1

1. Lock out the printer following Procedure 7.1, steps 1 to 4. Make sure the chamber has cooled below 40 °C.
2. Clean the inside of the door window with the plastic scraper and then with glass cleaner on a cloth. Do not spray cleaner into the chamber.
3. Wipe the door seal with a damp cloth. Look for cracks, flattened areas, hardening or pieces missing. Report any damage to maintenance; a damaged seal lets heat escape into the hall and lets fumes leak past the filter.
4. Open the side cabinet. Remove the spools and seal them in bags.
5. Vacuum the cabinet floor and the spool spindles. Wipe the humidity sensor window with a dry cloth.
6. Disconnect the feed tube at the cabinet end and blow it through with the low pressure air gun from the toolhead end towards the cabinet, so that debris does not fall into the extruder.
7. Reconnect the tube, refit the spools and close the cabinet.
8. Restore power and record the task.

### 7.5 Procedure 7.3: Replacing the internal filters

Authorization: M2

1. Lock out the printer following Procedure 7.1.
2. Put on the PPE given in Table 2.1 for changing filters.
3. Open the filter drawer at the lower rear of the chamber.
4. Lift out the particle prefilter and place it straight into a heavy duty bag. Do not shake or tap it.
5. If the carbon filter is due, lift it out and bag it in the same way.
6. Wipe the drawer with a damp disposable cloth and bag the cloth.
7. Fit the new filters with the airflow arrows pointing towards the rear wall.
8. Write the date and the hour counter reading on the label of each new filter.
9. Seal the bags and put them in the drum marked "Filters and contaminated waste".
10. Close the drawer, remove lockout and record the change.

### 7.6 Procedure 7.4: Nozzle inspection and cold pull

Authorization: O2 for the cold pull, M2 for inspection with the nozzle removed

A partially blocked nozzle causes thin walls, gaps between lines and rough top surfaces. The cold pull removes most partial blockages without taking the nozzle out.

1. Load a spool of M-PA12 or the cleaning filament kept in the maintenance cage.
2. Heat the hotend to the loading temperature of the material and purge 50 mm.
3. Set the hotend to 90 °C and let it cool with the extruder disengaged.
4. When the hotend reaches 90 °C, engage the extruder and select **MATERIAL > COLD PULL**. The extruder pulls the filament back sharply.
5. Inspect the tip of the pulled filament. A clean cone shaped tip with the shape of the nozzle bore means the nozzle is clear. Dark specks or fibre fragments mean the pull should be repeated.
6. Repeat up to five times. If the nozzle is still partly blocked, replace it (Procedure 7.5).
7. Record the result in the printer log.

To inspect a removed nozzle, look through the bore against a light with the bench magnifier. Replace the nozzle if the bore is oval, if the tip face is worn to a ridge or if the outlet has grown more than 0.1 mm over nominal (check with the pin gauges in the drawer marked "Nozzle gauges").

### 7.7 Procedure 7.5: Replacing the nozzle, heater cartridge or thermistor

Authorization: M2

Time required: 30 to 45 minutes, plus cooling time

Tools: 7 mm nozzle socket, torque wrench (0.5 to 5 N·m), 2.5 mm hex key, heat resistant gloves rated 300 °C, voltage tester, thermal paste kit, new nozzle or heater cartridge or thermistor as required, nozzle gauge set

This procedure covers three tasks on the toolhead that share the same preparation. The nozzle is replaced most often: when it is worn, when it has the wrong diameter for the next job, or when a blockage cannot be cleared by cold pulls. The heater cartridge and the thermistor are replaced at the interval in Table 7.1 and whenever fault code E-221, E-222 or E-230 recurs.

The nozzle must be tightened while hot. A nozzle tightened cold will leak molten material between the nozzle and the heat break once it reaches printing temperature, and the leaked material will coat the heater block and the wiring. For this reason the procedure has a hot stage (removing and fitting the nozzle) and a cold stage (working on the heater cartridge and thermistor).

**Part A: Preparation**

1. Confirm in Tablero that the printer has no job allocated. Mark it **MAINTENANCE** in the queue.
2. Unload the material (Procedure 6.2, steps 3 and 4).
3. Select **MAINTENANCE > TOOLHEAD SERVICE**. The toolhead moves to the front centre of the chamber and the plate lowers by 200 mm.
4. Wait for the chamber to cool below 40 °C. The hotend stays at the service temperature of 250 °C (KX-640) or 300 °C (KX-640HT).
5. Open the door and remove the toolhead front cover (two thumb screws).
6. Put on heat resistant gloves rated 300 °C.

**Part B: Replacing the nozzle (hot)**

7. Hold the heater block steady with the 7 mm spanner supplied in the toolhead kit. Never let the heater block turn; turning it twists the thermistor and heater wires and can break them inside the sleeve.
8. Unscrew the nozzle with the 7 mm nozzle socket. Place the hot nozzle in the steel tray, not on the bench.
9. Inspect the thread in the heater block for material residue. Clean with the brass brush if needed.
10. Screw in the new nozzle by hand until it stops, then back it off a quarter turn.
11. Set the torque wrench to 1.5 N·m for KX-640 nozzles and to 2.0 N·m for KX-640HT nozzles. Tighten the nozzle to this torque while the hotend is at service temperature. Do not exceed the torque: the heat break thread is thin and shears easily.
12. Update the nozzle record under **TOOLHEAD > NOZZLE** with the size, the type (brass, hardened steel or ruby tipped) and the date.

If you are replacing only the nozzle, go to Part D.

**Part C: Replacing the heater cartridge or the thermistor (cold)**

13. Select **MAINTENANCE > HEATERS OFF** and let the hotend cool below 45 °C. This takes about 20 minutes. Do not use the part cooling fan or compressed air to speed up cooling.
14. Lock out the printer following Procedure 7.1 in full, including the wall isolator and the nitrogen valve.
15. Remove the toolhead rear cover (four screws) to reach the heater block terminal strip.

WARNING: Locking out the main switch and the wall isolator does not make the hotend circuit dead on printers fitted with the cooperative's UPS module. The UPS keeps the controller and the hotend heater controller supplied after mains power is removed, and the controller can resume heating the hotend to its standby temperature without any action at the printer. In tests by the maintenance team the heater terminals stayed live for up to 25 minutes after the isolator was locked. Before you touch the heater cartridge, the thermistor or their wiring, open the left cabinet, press the **UPS OFF** button on the module, and then unplug the UPS output connector **J14** (orange, two pole, on the right side of the module). Hang the connector on the hook provided and fit your tag to it. Then test the hotend terminal strip with the voltage tester and confirm zero volts at all four terminals. If the screen of the printer is lit at any point after lockout, the UPS is still feeding the controller: stop and find out why. Two technicians were burned in 2024 by a heater cartridge that reheated while they were working on it, before this step was added.

16. Note the position of each wire on the terminal strip, or take a photo.
17. To replace the heater cartridge: loosen the clamp screw on the heater block with the 2.5 mm hex key, disconnect the two cartridge wires from the terminal strip and slide the cartridge out. If it is stuck, warm the block with the heat gun from the maintenance cage, not with the printer heater. Coat the new cartridge with a thin layer of thermal paste, slide it in until it is flush with the block on both sides and tighten the clamp screw to 0.8 N·m.
18. To replace the thermistor: remove the retaining plate screw, pull the thermistor out of its bore, disconnect its two wires from the terminal strip and fit the new thermistor in the same way. The thermistor must sit at the bottom of its bore; a thermistor half out of its bore reads low and the controller overheats the block to compensate.
19. Route the new wires along the original path and secure them with the high temperature ties. No wire may touch the heater block or the nozzle.
20. Refit the toolhead rear cover.
21. Reconnect J14 to the UPS module and press **UPS ON**. Check that the UPS status lamp turns green.
22. Remove lockout following Procedure 7.1 in reverse.

**Part D: Testing and return to service**

23. Select **MAINTENANCE > HEATER TEST**. The printer heats the hotend to service temperature and checks the heating rate and the sensor reading. The test must pass.
24. If you replaced the heater cartridge or the thermistor, run **MAINTENANCE > PID TUNE** for the hotend and save the result.
25. If you replaced the nozzle in Part B and the nozzle had been tightened cold at any time, retighten it hot following step 11.
26. Load material and purge 100 mm. Watch the nozzle and the heater block for leaks.
27. Refit the toolhead front cover and close the door.
28. Run the calibration print **CAL-01** and check the result against the reference card.
29. Record the work in the printer log and in Tablero, and set the printer back to **AVAILABLE**.

CAUTION: A heater cartridge that is not fully inserted can overheat and crack the heater block. If the heater test fails twice, do not try again; inform the maintenance lead.

### 7.8 Procedure 7.6: Belts and linear rails (X and Y axes)

Authorization: M2

1. Lock out the printer following Procedure 7.1.
2. Remove the gantry covers.
3. Check the tension of each X and Y belt with the belt tension meter. The target is the frequency given on the label inside the gantry cover (110 Hz for the X belt, 95 Hz for each Y belt). Adjust with the tensioner screws.
4. Inspect each belt for frayed edges, missing teeth or shiny worn areas. Replace a damaged belt (Level 3 if the gantry must be removed).
5. Wipe the linear rails with a lint free cloth. Do not use solvent on the carriage seals.
6. Apply the rail grease from the grey cartridge marked "Linear rails only" through the grease nipple on each carriage, two strokes per carriage.
7. Move each carriage by hand along its full travel five times to spread the grease.
8. Refit the covers, remove lockout and run **MAINTENANCE > AXIS TEST**.
9. Record the task.

### 7.9 Procedure 7.7: Z axis lead screws, nuts and guide rods

Authorization: M2

The build plate is carried by two lead screws and four guide rods. Wear on the lead screw nuts shows up first as faint horizontal lines at regular heights on printed parts (Z banding) and later as layer shifts in Z. A worn nut can also let the plate drop by a few millimetres when the motor brake releases, which is a crush hazard during maintenance.

1. Lower the plate fully onto its mechanical stops with **MAINTENANCE > PARK ALL**.
2. Lock out the printer following Procedure 7.1.
3. Remove the lower rear access panel.
4. Clean the lead screws with a lint free cloth and the citrus degreaser. Remove all old grease from the thread.
5. Inspect the thread for scoring, pitting or bright worn bands.
6. Check each nut for axial play: hold the screw and try to move the nut up and down. Any play you can feel by hand means the nut must be replaced (Level 3).
7. Apply the lead screw grease (white cartridge) along the full thread length.
8. Check each guide rod and bushing for play by pushing the plate sideways at each corner. Record the result.
9. Refit the panel, remove lockout and run **MAINTENANCE > Z TRAVEL TEST**, which moves the plate through its full travel three times while listening for noise from the motor current.
10. Record the task and the play readings.

### 7.10 Procedure 7.8: Plate levelling calibration

Authorization: M2

1. Heat the plate to 100 °C and the chamber to 50 °C and wait 20 minutes for the frame to settle.
2. Select **MAINTENANCE > PLATE MESH**. The probe measures a 9 × 9 grid.
3. Review the mesh. The difference between the highest and lowest points must be below 0.30 mm. If it is above, adjust the three plate levelling screws as the screen directs and run the mesh again.
4. Save the mesh and record the maximum deviation.

### 7.11 Procedure 7.9: UPS module test and battery replacement

Authorization: M2

1. Confirm the printer is in **IDLE**.
2. Open the left cabinet. Check that the UPS status lamp is green.
3. Switch off the wall isolator (no padlock needed for this test; stay at the isolator).
4. The UPS must keep the printer screen lit. Time how long it does so, up to a maximum of five minutes, then switch the isolator back on.
5. If the screen goes dark in less than five minutes, the battery must be replaced.
6. To replace the battery, lock out the printer following Procedure 7.1, press **UPS OFF**, unplug J14 and the battery connector, and exchange the battery pack (two screws). Reconnect, press **UPS ON** and wait for the lamp to turn green.
7. Record the test time and any replacement.

### 7.12 Procedure 7.10: Nitrogen suppression system functional test

Authorization: M3, with the cooperative's fire contractor

This test is carried out every six months by the fire contractor with an M3 technician. It checks the flame detectors, the discharge valve, the door lock timer and the alarm signal to Gate 1, using a test cylinder so that the main bank is not emptied. Results are recorded in the fire system log held by the Health and Safety Coordinator. A printer whose test is overdue must not run unattended.

### 7.13 Maintenance records and handover

Every maintenance task is recorded twice: in the printer log in Tablero, where it resets the interval counter, and on the paper card kept in the pocket on the left cabinet door, which any operator can read without logging in. The record shows the task, the date, the hour counter reading, the technician's initials, the parts used and anything found that needs follow up.

When a maintenance task cannot be finished within a shift, the technician leaves the printer locked out with their padlock, writes the status on the card and briefs the incoming technician in person. A printer must never be left half assembled without a lockout in place, even for a short break.

Parts removed from a printer because they are worn or damaged are labelled with the printer number and the date and kept for one month in the "removed parts" crate, so that the maintenance lead can review them if a fault pattern appears.

### 7.13 Spare parts

The maintenance cage holds a minimum stock of consumables and critical spares for the twelve active printers. The maintenance lead reviews the stock monthly.

**Table 7.2: Minimum spare parts stock**

| Part | Minimum stock |
|---|---|
| Nozzles, brass, each size | 10 |
| Nozzles, hardened steel, each size | 6 |
| Nozzles, ruby tipped, 0.6 mm | 2 |
| Heater cartridges, KX-640 | 4 |
| Heater cartridges, KX-640HT | 3 |
| Thermistors | 6 |
| Particle prefilters | 12 |
| Carbon filters | 6 |
| Spring steel print sheets | 8 |
| X and Y belts | 2 sets |
| Lead screw nuts | 4 |
| UPS battery packs | 2 |
| Door seals | 2 |

---

## 8. Troubleshooting and recovery

### 8.1 How to use this chapter

When a printer stops with a fault, the screen shows a fault code and a short message. Find the code in Table 8.1, which gives the likely cause and the procedure to follow. If the code is not in the table, or the recommended action does not clear the fault, mark the printer **HOLD** in Tablero and call maintenance. Do not restart a job more than twice after the same fault.

Many faults are caused by material that has absorbed moisture, by a worn nozzle or by a dirty print sheet. Check these first.

**Table 8.1: Common fault codes**

| Code | Message | Likely cause | Action |
|---|---|---|---|
| E-101 | Door open during motion | Door opened without pause, interlock fault | Close door; if repeated, Level 3 check of interlock |
| E-112 | Vacuum lost | Sheet not seated, debris under sheet, pump fault | Procedure 8.2 |
| E-131 | Feed obstruction | Tangled spool, fused filament, blocked feed tube | Procedure 8.3 |
| E-132 | Filament runout | Spool empty or filament broken | Load material and resume |
| E-140 | Extruder skipping | Partial nozzle blockage, nozzle too close to plate | Procedure 8.4 |
| E-205 | Plate heating too slow | Heater fault, loose connector | Call maintenance |
| E-214 | Plate temperature deviation | Draught from open door, sensor fault | Close door; if repeated, call maintenance |
| E-221 | Hotend heating too slow | Heater cartridge failing | Procedure 7.5 |
| E-222 | Hotend temperature deviation | Thermistor loose or failing | Procedure 7.5 |
| E-230 | Hotend thermal runaway | Thermistor out of bore, heater stuck on | Procedure 8.6 |
| E-301 | Chamber heating too slow | Door seal damaged, heater fan fault | Procedure 8.7 |
| E-305 | Chamber over limit | Set point error, heater controller fault, hall too hot | Procedure 8.7 |
| E-340 | Chamber sensor fault | Sensor disconnected | Call maintenance |
| E-410 | Probe failed | Debris on probe, probe cable | Clean probe tip; if repeated, call maintenance |
| E-422 | Mesh out of range | Plate not level, sheet not seated | Procedure 7.8 |
| E-505 | Layer shift X or Y | Collision with curled part, belt tension | Procedure 8.5 |
| E-510 | Z position lost | Lead screw nut wear, brake fault | Procedure 8.5 |
| E-601 | Exhaust flow low | Duct crushed, hall exhaust fault | Check duct; call maintenance |
| E-702 | UPS fault | Battery failed, J14 disconnected | Procedure 7.9 |
| E-800 | Flame detected | Fire in chamber | Chapter 9, then Procedure 8.9 |
| E-801 | Suppression discharged | Automatic or manual discharge | Chapter 9, then Procedure 8.9 |

**Table 8.2: Print quality problems without a fault code**

| Symptom | Likely causes | What to check first |
|---|---|---|
| Corners lifting (warping) | Chamber too cool for the material, draught, dirty sheet | Door seal, sheet cleanliness, chamber set point in the profile |
| Thin strings between features | Wet material, hotend too hot | Drying record of the spool |
| Rough, bubbly surface and popping sound | Wet material | Dry the spool again before continuing |
| Gaps between lines on top surfaces | Partial nozzle blockage, worn nozzle | Nozzle hours, cold pull |
| Regular horizontal lines at fixed heights | Lead screw or nut wear, dry lead screws | Date of last lead screw service |
| Layers separating (delamination) | Chamber too cool, part cooling fan too strong, wet material | Profile settings, drying record |
| Dimensions too large on all features | Wrong material profile, over extrusion | Material code on screen against job card |
| Dark specks in light coloured parts | Degraded material in the hotend | Purge, cold pull |
| Part sticks too hard and damages the sheet | Plate too hot, wrong adhesive | Material profile, adhesive used |

Problems without a fault code are recorded in Tablero with the job number so that Materials and Quality can spot repeated issues across printers.

### 8.2 Procedure 8.1: Part detached from the plate

Authorization: O1

A part that comes loose can be dragged by the toolhead, wrap material around the hotend and, in the worst case, start a fire.

1. Press **PAUSE**. If the toolhead is entangled in material, press the emergency stop instead.
2. Wait for **PAUSED. DOOR RELEASE AVAILABLE**. Put on heat resistant gloves.
3. Open the door and remove the detached part and any loose strands. Do not pull material that is stuck to the hotend: cut it with the flush cutters and leave the rest for maintenance.
4. Stop the job. The job cannot be resumed once the part has moved.
5. Inspect the sheet and the probe tip. Clean the sheet.
6. Record the failure in Tablero with the likely cause (cold first layer, dirty sheet, wet material, warping).

### 8.3 Procedure 8.2: Vacuum lost (E-112)

Authorization: O1

1. If the error occurs before printing starts, lift the sheet, clean the plate surface and the underside of the sheet, and refit.
2. If it occurs during printing, the printer pauses automatically. Check that the sheet is seated against the rear pins. Do not press on the sheet if a part is attached.
3. Select **PLATE > VACUUM ON**. If the screen shows **SHEET HELD**, resume.
4. If the vacuum does not hold, stop the job and call maintenance.

### 8.4 Procedure 8.3: Feed obstruction (E-131)

Authorization: O1

1. Open the side cabinet and check the spool turns freely by hand.
2. Look for crossed windings on the spool. If the filament is trapped under another winding, cut it, free the end and refeed.
3. If the filament is fused to itself on the reel (shiny, flattened areas), the spool was overheated in the dryer. Replace the spool and report it to Materials and Quality.
4. Check the feed tube for kinks.
5. Resume. If the fault recurs within an hour, stop the job and call maintenance.

### 8.5 Procedure 8.4: Extruder skipping (E-140)

Authorization: O2

1. Pause the job and watch the extruder gear through the inspection window.
2. If the first layers were very flat and transparent, the nozzle was too close to the plate. Stop the job and restart with a raised Z offset.
3. If skipping occurs later in the job, the nozzle is probably partly blocked. Stop the job and carry out a cold pull (Procedure 7.4).
4. For filled materials, check the nozzle hours. A worn nozzle can show as skipping because the bore has grown and the extruder cannot keep up.

### 8.6 Procedure 8.5: Layer shifts (E-505, E-510)

Authorization: O2, M2 for checks inside the gantry

1. Stop the job and remove the part.
2. Look at the part for curled edges where the shift started. If the edges curled up, the toolhead probably hit them. Review the cooling and chamber settings with Materials and Quality.
3. If there is no curl, check the belt tension (Procedure 7.6).
4. For E-510, check the lead screw nuts and the brake (Procedure 7.7), and check the maintenance record: Z faults are more common on printers overdue for lead screw maintenance.

### 8.7 Procedure 8.6: Hotend thermal runaway (E-230)

Authorization: M2

The printer has already cut power to the hotend heater when this code appears. Treat the hotend as hot.

1. Do not open the door until the hotend reads below 100 °C and there is no smoke in the chamber. If there is smoke or flame, go to Chapter 9.
2. Lock out the printer following Procedure 7.1, including the UPS steps in Procedure 7.5, Part C.
3. Check the thermistor seating and wiring. A thermistor pulled out of its bore is the most common cause.
4. Replace the thermistor or the heater cartridge as needed (Procedure 7.5).
5. Run the heater test and a PID tune before returning the printer to service.
6. Thermal runaway is reported on form VS-F-07 as a near miss even when there was no smoke.

### 8.8 Procedure 8.7: Chamber temperature problems (E-301, E-305)

Authorization: O2 for checks, M3 for work on chamber heaters

1. For E-305 (chamber over limit), the printer stops the chamber heaters. Check the set point in the job. Tablero should have refused a set point above the cooperative limit; if a job reached the printer with a higher set point, stop it and report the job number to the maintenance lead and to Materials and Quality.
2. Check the room temperature in Hall 3. On hot afternoons in April and May the hall has reached 31 °C, and a printer next to a running KX-640HT can gain several degrees.
3. If the set point and the room are normal, the heater controller may be faulty. Mark the printer **HOLD** and call an M3 technician.
4. For E-301 (heating too slow), check the door seal and the exhaust duct connection. A damaged seal is the most common cause. Inspect the seal along its whole length for hard, flattened or cracked areas.
5. Any E-305 that lasted more than two minutes is a safety incident under Section 2.11.

### 8.9 Procedure 8.8: Recovering from a power failure

Authorization: O2

1. During a mains failure, the UPS keeps the controller and the hotend and plate heater controllers supplied. The screen shows **ON UPS**.
2. If the generator takes over within the UPS time, the printer continues printing and records the event. Check the part at the next round.
3. If power is not restored within the UPS time, the printer saves the job position and shuts down. When power returns, it shows **RECOVER JOB?**
4. A job can be recovered only if the part is still firmly attached and the plate stayed above the material's release temperature. Check through the window.
5. Select **RECOVER**. The printer reheats, homes X and Y away from the part and resumes from the saved layer.
6. Watch the first recovered layers. If they do not bond, stop the job.

### 8.10 Procedure 8.9: Recovering a printer after a suppression discharge

Authorization: Shift supervisor and M3 technician together. Return to service: Health and Safety Coordinator only (Section 2.11)

Time required: about 2 hours for inspection, plus the time needed for the incident review

This procedure begins after the emergency actions in Chapter 9 have been completed and the first aid team or the fire service, if called, has left the scene or handed it back to the supervisor. It covers safe opening of the chamber, inspection, cleaning and preparation for the incident review. It applies to every discharge, whether triggered by the flame detectors or by an operator pressing **SUPPRESS**, and whether or not there was a real fire.

1. Confirm with Gate 1 that the alarm has been acknowledged and that the printer number on the alarm panel matches the printer you are recovering.
2. Check from outside the chamber, through the window, that there is no visible flame, glow or smoke. If there is, do not continue: go back to Chapter 9.
3. Confirm that the printer shows **SUPPRESSED** and that all heaters show as off.
4. Lock out the printer following Procedure 7.1, including the UPS steps in Procedure 7.5, Part C. Do not close the nitrogen valve yet.
5. Switch on the portable oxygen monitor from the maintenance cage and clip it at chest height.

WARNING: The door lock timer releases the door 5 minutes after a discharge. That timer only protects the door mechanism; it does not mean the chamber is safe to open. Do not open the chamber door until at least 15 minutes have passed since the discharge, timed from the alarm record at Gate 1, even if the door has already unlocked and even if the fire appears to be out. Opening the door earlier lets air back into a chamber where the part, the hotend and any residues can still be above the temperature at which they reignite, and a fire that reignites with the door open cannot be suppressed again until the cylinder bank has been recharged. It also releases a cloud of nitrogen at face height that can make a person lose consciousness without warning. When the 15 minutes have passed, stand to the side of the door, open it a hand's width, and keep watching the oxygen monitor. If the monitor alarms, close the door, step back and wait another 10 minutes.

6. When the door is fully open and the oxygen monitor reads normally, look into the chamber with a torch. Note the position of the toolhead, the condition of the part and any burned material.
7. Photograph the chamber before touching anything. Download the last two hours of the chamber camera recording and attach both to the incident report.
8. Remove the part and any burned material into a steel bin with a lid. Do not put burned material in the normal waste bins.
9. Close the nitrogen valve for the printer and tag it.
10. Inspect the hotend, the wiring loom, the chamber heaters, the flame detectors and the door seal for heat damage. List every damaged item.
11. Replace both internal filters (Procedure 7.3), even if they appear undamaged.
12. Clean the chamber with the vacuum cleaner marked "Hall 3, chamber only" and then with damp cloths.
13. Inform the maintenance lead that the nitrogen cylinder bank must be recharged. No printer in the same row may run unattended until the bank pressure is back in the green sector.
14. Leave the printer locked out and tagged **OUT OF SERVICE: SAFETY**.
15. Complete the incident report on form VS-F-07 and deliver it to the Health and Safety Coordinator.

The printer remains out of service until the Coordinator signs the return to service section. Before she does so, the maintenance team must replace every damaged item, the suppression system must pass a functional test (Procedure 7.10) and the printer must pass the calibration print **CAL-01**.

---

## 9. Emergency procedures

### 9.1 General

In any emergency, protect people first, then the building, then the equipment. Call Gate 1 on extension 2100, or use the red emergency telephones at each end of the print floor, which connect directly to Gate 1. Give your name, the location (Hall 3, row and printer number) and what has happened.

Emergency procedures are practised in a drill once every quarter on each shift. The Health and Safety Coordinator records attendance.

### 9.2 Emergency stop

Press the red emergency stop button on the front of the printer to stop all motion and cut power to all heaters at once. Use it when a person is at risk, when the toolhead is entangled, or when you see smoke or a flame that has not yet triggered the suppression system.

After an emergency stop, the job cannot be resumed. To reset, twist the button to release it, then confirm the reset on the screen. Record every emergency stop in the shift log, with the reason.

### 9.3 Fire or smoke inside a chamber

1. If the suppression system has not already discharged, press the emergency stop and then lift the cover and press **SUPPRESS**.
2. Do not open the chamber door.
3. Call Gate 1 on 2100.
4. Clear the row of people. Close the doors of the dry room and the material store.
5. Stay at a safe distance and keep watching the chamber through the window until the supervisor arrives.
6. If smoke escapes from the printer into the hall, or if the fire spreads outside the chamber, sound the fire alarm with the nearest manual call point and evacuate Hall 3.

When the emergency is over, the printer is recovered following Procedure 8.9. Nobody opens the chamber before that procedure is started.

### 9.4 Fire outside a chamber

1. Sound the fire alarm with the nearest manual call point.
2. Call Gate 1 on 2100.
3. Only if you have been trained and the fire is small, use the CO2 extinguisher at the end of the row. Keep your exit behind you.
4. If the fire is not out within the time it takes to empty one extinguisher, leave and close the doors behind you.

### 9.5 Burns

1. Cool the burn under cool running water at the eye wash and burn station for at least 20 minutes. Do not use ice.
2. Remove rings or watches near the burn before swelling starts.
3. Do not remove molten plastic stuck to the skin. Keep cooling.
4. Call Gate 1 for the first aid team.
5. Report on form VS-F-07.

### 9.6 Electric shock

1. Do not touch the person if they may still be in contact with the source. Switch off the wall isolator or use the main emergency switch at the Hall 3 distribution board.
2. Call Gate 1 for the first aid team and an ambulance.
3. If the person is not breathing, start resuscitation if you are trained.
4. Any person who has had an electric shock, even a mild one, must be seen by the plant doctor the same day.

### 9.7 Nitrogen release and low oxygen alarm

The cylinder bank behind the maintenance cage and the pipes to each printer hold nitrogen under pressure. A leak can lower the oxygen in the hall near the floor, especially in the maintenance cage. Two fixed oxygen monitors are mounted in Hall 3: one in the maintenance cage and one at the end of row D.

1. If an oxygen monitor alarms, leave the area at once. Do not try to find the leak.
2. Call Gate 1.
3. Do not re-enter until maintenance has ventilated the area and the monitor reads normally.

### 9.8 Evacuation

When the fire alarm sounds, stop work, press the emergency stop on any printer you are operating if you can do so in passing, and leave by the nearest marked exit. The assembly point for Hall 3 is the car park in front of Gate 1. Supervisors take the shift log to the assembly point to check that everyone is out.

### 9.9 After an emergency

After any emergency, including a drill that reveals a problem, the shift supervisor holds a short review with the people involved before the end of the shift. The review records what happened, what worked, what did not, and any immediate actions. It does not look for someone to blame. The notes go to the Health and Safety Coordinator with the incident report.

Equipment used in an emergency is checked and replaced before the next shift: extinguishers, first aid supplies, the portable oxygen monitor and the eye wash station. The supervisor records the check in the shift log.

---

## 10. Service bulletins and fleet notices

### 10.1 About service bulletins

Service bulletins (SB) record changes to maintenance, settings or parts that apply to the fleet. They come from two sources: the manufacturer's technical notices, which the maintenance lead reviews and adopts or rejects, and the cooperative's own findings from incidents and fault analysis. A service bulletin takes effect on the date shown and overrides any value in Chapters 5 to 8 that it mentions. Chapter 10 is updated at every revision of this manual; the tables in the earlier chapters are updated only when the manual is reissued.

**Table 10.1: Service bulletins in force**

| Bulletin | Effective date | Source | Subject |
|---|---|---|---|
| SB-2025-04 | 3 November 2025 | Manufacturer | Replacement feed tube with a lower friction liner |
| SB-2026-01 | 20 January 2026 | Manufacturer | Firmware KOS 3.8 |
| SB-2026-02 | 6 April 2026 | Cooperative | Nozzle torque for ruby tipped nozzles |
| SB-2026-03 | 15 September 2026 | Cooperative | Z axis lead screw maintenance interval |
| SB-2026-04 | 13 October 2026 | Manufacturer | Revised door seal kit for KX-640HT |

### 10.2 SB-2025-04: Feed tube liner

The manufacturer has introduced a feed tube with a lower friction liner that reduces feed obstructions on long tubes. Replace the feed tube on each printer at its next Level 2 service. The old tubes may be kept as spares for KX-12 only. Status: completed on all active printers in February 2026.

### 10.3 SB-2026-01: Firmware KOS 3.8

KOS 3.8 adds the **RECOVER JOB** function used in Procedure 8.8 and improves the thermal runaway check on the hotend. It also allows the cooperative to lock the chamber ceiling parameter CH_MAX. The update was installed on all active printers between 20 January and 2 February 2026 by the maintenance lead. Printers must not be downgraded.

### 10.4 SB-2026-02: Torque for ruby tipped nozzles

Ruby tipped nozzles have a steel body with a jewel insert that can crack if over tightened. Tighten ruby tipped nozzles to 1.2 N·m on both printer versions, instead of the values in Procedure 7.5, step 11. All other nozzle types keep the values in Procedure 7.5.

### 10.5 SB-2026-03: Z axis lead screw maintenance interval

**Background.** Between March and August 2026 the fleet recorded eleven E-510 faults (Z position lost), on KX-03, KX-08 and KX-10. All three printers mainly run filled materials, and all three were within the 500 print hour interval for lead screw maintenance when the faults occurred. Inspection found dry threads and early wear on the nuts. The analysis by the maintenance lead concluded that fine fibre dust settles on the lead screws and absorbs the grease much faster than the original interval assumed. Inspection of the other printers found the same effect, to a lesser degree, on printers running unfilled materials.

**Change.** With effect from 15 September 2026, the interval for the task "Inspect and lubricate Z axis lead screws and nuts" (Table 7.1, Procedure 7.7) is reduced from 500 print hours to **300 print hours on all printers in the fleet**, whatever the material they run. The interval for checking guide rods and bushings is unchanged.

**Implementation.** Tablero was reconfigured on 15 September 2026 to raise the lead screw task at 300 print hours. Printers that had already passed 300 hours since their last lead screw service on that date were serviced within two weeks. Table 7.1 will show the new interval when the manual is reissued; until then, read Table 7.1 with this bulletin.

### 10.6 SB-2026-04: Door seal kit for KX-640HT

The manufacturer has issued a revised door seal kit for the KX-640HT, made of a silicone compound with better resistance to long periods of heat. The kit is on order for KX-05, KX-09 and KX-13. Until the new seals are fitted, inspect the door seals of these three printers monthly instead of quarterly, using Procedure 7.2, step 3. The new kit does not change any temperature limit in this manual.

---

## 11. Training, authorization and records

### 11.1 Authorization levels

| Level | Title | Training required | Main permissions |
|---|---|---|---|
| O1 | Operator | Hall 3 induction, Chapter 2 reading record, 3 supervised shifts, practical test | Start of shift checks, loading material, starting jobs up to 24 hours, part removal, Level 1 maintenance |
| O2 | Senior operator | O1 plus 3 months experience, first layer and fault recovery training | Jobs longer than 24 hours, recovery procedures in Chapter 8 marked O2, escorting visitors |
| M2 | Maintenance technician | Technical qualification, cooperative maintenance course, LOTO course | Level 2 maintenance |
| M3 | Senior maintenance technician | M2 plus 1 year experience, electrical safety course; Kestrova T3 service card for Level 3 work | Level 3 maintenance, nitrogen system work, rear panel |

Authorizations are reviewed every year. An operator who has not worked in Hall 3 for more than three months must repeat the practical test before returning to unsupervised work.

### 11.2 Induction programme

New Hall 3 staff follow a structured induction before they receive level O1:

| Day | Content |
|---|---|
| Day 1 | Plant induction at Gate 1; Hall 3 tour; reading of Chapters 1 and 2 with the Health and Safety Coordinator; PPE issue and fit test |
| Day 2 | Printer states, control panel and Tablero; start of shift checks under supervision; emergency stop and SUPPRESS button demonstration |
| Day 3 | Materials and drying; loading and changing material; preparing the build plate |
| Days 4 to 6 | Three supervised shifts on the print floor, one on each shift pattern if possible |
| Day 7 | Practical test with the shift supervisor and written questions on Chapter 2 |

Trainees may not carry out any task alone until they have passed the practical test. During induction they wear a green armband so that other staff can see that they are being trained.

### 11.3 Training records

The Health and Safety Coordinator keeps the reading records for Chapter 2 and the drill attendance lists. The Additive Manufacturing Area lead keeps the authorization register. The maintenance lead keeps the list of T3 service card holders.

### 11.4 Records and retention

| Record | Form or system | Kept by | Retention |
|---|---|---|---|
| Start of shift checklist | VS-F-02 | Shift supervisor | 1 year |
| Shift log | Binder at operator desk, scanned weekly | Shift supervisor | 3 years |
| Printer log | Tablero | Additive Manufacturing Area | Life of printer plus 2 years |
| Lockout log | Binder in maintenance cage | Maintenance lead | 3 years |
| Incident and near miss reports | VS-F-07 | Health and Safety Coordinator | 10 years |
| Commissioning checks | VS-F-12 | Maintenance lead | Life of printer |
| Fire system log | Fire contractor report | Health and Safety Coordinator | 10 years |
| Drying and dryer logs | Spool labels and dryer log | Materials and Quality | 2 years |

---

## 12. Appendices

### Appendix A: Glossary

| Term | Meaning |
|---|---|
| Build chamber | The closed, heated space inside the enclosure where the part is printed |
| Build plate | The heated aluminium plate that carries the print sheet and moves in Z |
| Cold pull | Cleaning a nozzle by pulling filament out at a low temperature so that it carries debris with it |
| CH_MAX | Locked firmware parameter that sets the highest chamber set point the printer accepts |
| First article | The first print of a new part design, which must be watched for the whole job |
| Heat break | The thin walled tube between the cool and hot parts of the hotend |
| Hotend | The heated assembly that melts the filament: heater block, heater cartridge, thermistor, nozzle and heat break |
| Lead screw | Threaded shaft that moves the build plate up and down |
| Print hour | One hour with a job running and the extruder heaters on, as counted by the printer |
| Purge | Pushing material through the nozzle to clear the previous material or to prime the nozzle |
| Release temperature | The chamber temperature at which the door unlocks after a job |
| Spring steel sheet | Removable flexible sheet with the print surface, held to the plate by vacuum |
| Suppression system | The cooperative's nitrogen flooding system for the build chamber |
| Tablero | The cooperative's job queue software |
| Thermal runaway | A heater that keeps heating because its temperature reading is wrong |
| T3 service card | The manufacturer's certification for Level 3 service work |
| UPS module | The battery unit fitted by the cooperative to keep the controller and some heaters running during short power cuts |
| Z offset | Fine adjustment of the distance between nozzle and print sheet for the first layer |

### Appendix B: Forms

| Form | Title | Where kept |
|---|---|---|
| VS-F-02 | Start of shift checklist | Operator desk, pad of blank forms |
| VS-F-07 | Incident and near miss report | Operator desk and intranet |
| VS-F-09 | Material approval request | Materials and Quality office |
| VS-F-12 | Printer commissioning checks | Maintenance cage |
| VS-F-15 | Visitor escort record | Operator desk |

**Form VS-F-02: Start of shift checklist (layout)**

| Printer | Exhaust green | Display clear | Nitrogen in green | UPS lamp green | Chamber clear | Floor clear | E-stop out, SUPPRESS sealed | Initials |
|---|---|---|---|---|---|---|---|---|
| KX-__ | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | |

### Appendix C: Torque and consumables reference

**Table C.1: Torque values**

| Fastener | Torque |
|---|---|
| Nozzle, KX-640 (brass or hardened steel), hot | 1.5 N·m |
| Nozzle, KX-640HT (brass or hardened steel), hot | 2.0 N·m |
| Nozzle, ruby tipped, both versions, hot (SB-2026-02) | 1.2 N·m |
| Heater block clamp screw | 0.8 N·m |
| Toolhead cover screws | 0.6 N·m |
| Gantry cover screws | 2.5 N·m |
| Lower rear access panel screws | 3.0 N·m |

**Table C.2: Lubricants and cleaning agents**

| Use | Product (store code) |
|---|---|
| X and Y linear rails | Rail grease, grey cartridge (LUB-02) |
| Z lead screws | Lead screw grease, white cartridge (LUB-05) |
| Lead screw cleaning | Citrus degreaser (CLN-11) |
| Print sheets and window | Isopropyl alcohol 99 % (CLN-01) |
| Heater cartridge fitting | Thermal paste kit (TH-03) |

---

## 13. Revision log

This log lists every revision of this manual. The body of the manual is reissued once a year. Between reissues, approved changes are recorded here and in Chapter 10. **Where an entry in this log conflicts with the body of the manual, the entry in this log governs.**

**Table 13.1: Revision history**

| Revision | Date | Sections | Summary of change | Approved |
|---|---|---|---|---|
| 1.0 | 12 July 2021 | All | First edition for four printers | TC-2021-05 |
| 2.0 | 7 March 2022 | All | Second edition. Fleet extended; KX-640HT added; materials table extended | TC-2022-02 |
| 3.0 | 30 January 2023 | 2, 3, 6, 7 | Third edition. Nitrogen suppression system and UPS modules added; Procedure 8.9 added | TC-2023-01 |
| 3.1 | 18 September 2024 | 7.5 | UPS isolation step and J14 disconnection added to Procedure 7.5 after two burn injuries (IR-2024-006) | TC-2024-08 |
| 4.0 | 15 June 2026 | All | Fourth edition. Fleet register updated after retirement of KX-07 and KX-11; firmware KOS 3.8; SB-2025-04 to SB-2026-02 included | TC-2026-06 |
| 4.1 | 15 September 2026 | 10 | SB-2026-03 added (Z axis lead screw interval). Table 7.1 not reissued | TC-2026-09 |
| 4.2 | 3 November 2026 | 2.4, 3.3, 5.1, 6.9, 10, 13 | Chamber temperature limit reduced for all printers (see entry below); SB-2026-04 added | TC-2026-11 |

### 13.1 Revision 4.2 in detail: chamber temperature limit

**Change.** With effect from 3 November 2026, the maximum permitted build chamber temperature on every printer in the fleet, KX-640 and KX-640HT alike, is reduced from 85 °C to **75 °C**. This replaces the cooperative limit stated in Section 2.4, Table 2.2, Table 3.2 and Section 6.9. The rule in Section 2.4 about deviations (pause the job and inform the supervisor if the measured chamber temperature exceeds the limit by more than 3 °C for more than two minutes) now applies to the 75 °C limit.

**Reason.** On 9 October 2026, KX-09 was running a 52 hour customer job in M-PEIA with the chamber at 85 °C. In the 41st hour the door seal along the top edge softened, lost its shape and pulled away from the frame. Hot chamber air and fumes escaped into the hall above the printer until the exhaust status light turned amber and an operator on her round noticed the smell. Nobody was hurt. The investigation (incident report IR-2026-019) found that the seal compound on the KX-640HT is rated by its supplier for continuous use at 80 °C, not at the chamber rating of the printer, and that the insulation of the chamber camera cable on KX-09 and KX-13 had also started to harden. The Technical Committee concluded at meeting TC-2026-11 that a sustained chamber temperature of 85 °C was too close to the limits of these components and that a margin was needed for all printers, not only the HT version.

**Implementation.** The maintenance lead set the locked parameter CH_MAX to 75 °C on all twelve active printers on 31 October and 1 November 2026, and Tablero now rejects any job with a chamber set point above 75 °C. Jobs in M-PEIA and M-PPSU, which need 80 °C or more, are suspended until Materials and Quality qualify new profiles within the new limit. Jobs in M-PC and M-PK are capped at a chamber set point of 75 °C. KX-09 remains out of service until its seal is replaced with the kit described in SB-2026-04 and the Health and Safety Coordinator signs its return to service.

**Status of the body text.** The body of this edition still shows the earlier 85 °C limit in Sections 2.4 and 6.9 and in Tables 2.2, 3.2 and 5.1. These will be corrected when the manual is reissued. Until then, the 75 °C limit in this entry is binding. Fitting the new seal kit does not restore the earlier limit; any future increase requires a new revision approved by the Technical Committee and the Health and Safety Coordinator.

*End of document VS-OPS-AM-001, revision 4.2.*
