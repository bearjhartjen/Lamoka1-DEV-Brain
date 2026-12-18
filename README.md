<p align="center">
<a href="https://github.com/flamingoandcactus/Lamoka1-DEV-Brain">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="Images/lamoka1-dev-brain-header-dark.svg">
<img alt="Lamoka1-DEV-Brain" src="Images/lamoka1-dev-brain-header-light.svg" width="928">
</picture>
</a>
</p>

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="Images/lamoka1-dev-brain-render-rotate-dark.gif">
<img src="Images/lamoka1-dev-brain-render-rotate-light.gif" alt="Lamoka1 DEV Brain rotating render" width="500">
</picture>
<br>
</p>




## Brief overview 

The Lamoka1-DEV-Brain was created to establish a baseline of creation capability. It is simply a development board, no fancy bells or whistles. We will work on improving the dev brain line to make an awesome, barebones, transparent development interface



## Status 

Lamoka1-DEV-Brain-R1 has been verified and even passed a [test](TESTS.md). We are currently laying out version 1.1 (REV-1.1). Untested products will get [this](Images/Untested-marker.png) silkscreen marker. The dev brain series features major/minor versioning [markers](Images/Versioning-silkscreen.png) on their silkscreens that correspond to GitHub releases. You can find out whether or not the current KiCad files are in development by [this](Images/Not-finished-marker.png) indicator on the silkscreen. For more information on how we version our products, head [here](https://flamingoandcactus.com/versioning.html)



## Features

The biggest thing we can say about the physical properties of this unit is that it's built off of the RP2354A. Other than that, it has a 13 pin header with GPIO access, a push button for interface, ten addressable RGB LEDs, also for interface, and a USB-C port for its sole supply of power, and firmware flashing/data access



## Getting started

We have released an [ordering guide](https://flamingoandcactus.com/lamoka1-dev-brain-order.html) if you'd like to order your own version of R1 through a streamlined process



## Bill of materials

To view our full list of components for the Lamoka1-DEV-Brain-R1 unit, check out our [CSV file](HARDWARE/Kicad%20files/Lamoka1-DEV-board.csv), or the [interactive BOM](https://htmlpreview.github.io/?https://raw.githubusercontent.com/flamingoandcactus/Lamoka1-DEV-Brain/master/HARDWARE/Kicad%20files/BOM/Lamoka1-DEV-Brain.html)



## Design files 

All KiCad files are included in this repository [here](HARDWARE/Kicad%20files)



## Safety 

To the best of our knowledge and review, everything we explicitly release as a working unit (Lamoka1-DEV-Brain-R1 is a working unit), is free from dangerous or hazardous properties, with that being said, we do encourage users to conduct their own verification



## Software support

More detailed information can be found [here](SOFTWARE/README.md)

### Supported languages

- C++ (Arduino framework, `.ino` sketches)
- MicroPython (Good ol' `.py` application scripts)

### Supported architectures

- ARM Cortex-M33 (C++, MicroPython included)
- RISC-V Hazard3 (Only C++ included)



## Certification 

The Lamoka1-DEV-Brain has been certified by the [Open Source Hardware Association](https://certification.oshwa.org/) (OSHWA) under [UID US002890](https://certification.oshwa.org/list.html)

For certified products, we use the same major/minor versioning methods explained [here.](https://flamingoandcactus.com/versioning.html) Major revisions are re-certified, and minor versions are kept under the last certification, documentation may change slightly while under the same UID. This allows us to keep developing and improving quickly. This is our best judgement after viewing the [OSHWA FAQ](https://certification.oshwa.org/basics/faq.html)



## Licensing

This repository and all (respective) applicable contents are licensed under the [CERN-OHL-W-2.0 license](LICENSE-HARD) and the [GPL-3.0 license](LICENSE-SOFT)



## Contact

This repository is managed by Flamingo & Cactus group, an organization dedicated to providing optimal and just experiences to as many people as possible. You can contact us at Flamingoncactusgroup@gmail.com, or head to our [website](https://flamingoandcactus.com/contact.html) and fill out a contact form on there. Both will end up in our inbox and will be viewed within a week



---

<div align="center">

[![RepoGrade](https://www.repo-grade.com/api/badge/flamingoandcactus/Lamoka1-DEV-Brain)](https://www.repo-grade.com/report/flamingoandcactus/Lamoka1-DEV-Brain)

</div>


