# Portal Interface Engine V1.8

## Brief overview

PIE V1.8 is the firmware interface of the Lamoka1-DEV-Brain. One button and ten RGB LEDs bring you into the whole interface

## Flashing

For install and flashing of a (relatively stable) OS, follow the [step-by-step guide](https://flamingoandcactus.com/lamoka1-dev-brain-order.html).

## MicroPython install

1. Hold SW1 and plug the board into USB; release SW1 when the `RP2350` drive appears on your computer
2. Download the firmware and script:
   ```sh
   curl -fLO "https://raw.githubusercontent.com/flamingoandcactus/Lamoka1-DEV-Brain/master/SOFTWARE/Portal%20Interface%20Engine/V1.8-ARM-MicroPython.uf2"
   curl -fLO "https://raw.githubusercontent.com/flamingoandcactus/Lamoka1-DEV-Brain/master/SOFTWARE/Portal%20Interface%20Engine/V1.8-ARM-MicroPython.py"
   ```
3. Flash the firmware:
   ```sh
   cp V1.8-ARM-MicroPython.uf2 /run/media/$USER/RP2350/  # /media/$USER/RP2350/ on Ubuntu/Debian, /Volumes/RP2350/ on macOS
   ```
4. Install mpremote:
   ```sh
   python3 -m pip install --user mpremote
   ```
5. Copy the script to the board as `main.py`:
   ```sh
   python3 -m mpremote cp V1.8-ARM-MicroPython.py :main.py
   ```
6. Reset the board:
   ```sh
   python3 -m mpremote reset
   ```

## Contents of this folder

| File | Brief explanation |
| --- | --- |
| [V1.8-ARM-C++.ino](Portal%20Interface%20Engine/V1.8-ARM-C++.ino) | PIE V1.8 C++ source for the ARM Cortex-M33 build |
| [V1.8-ARM-C++.uf2](Portal%20Interface%20Engine/V1.8-ARM-C++.uf2) | Prebuilt ARM Cortex-M33 C++ firmware for flashing over USB |
| [V1.8-ARM-MicroPython.py](Portal%20Interface%20Engine/V1.8-ARM-MicroPython.py) | PIE V1.8 MicroPython script for the ARM Cortex-M33 build |
| [V1.8-ARM-MicroPython.uf2](Portal%20Interface%20Engine/V1.8-ARM-MicroPython.uf2) | Prebuilt ARM Cortex-M33 MicroPython firmware for flashing over USB |
| [V1.8-RISC-V-C++.ino](Portal%20Interface%20Engine/V1.8-RISC-V-C++.ino) | PIE V1.8 C++ source for the RISC-V Hazard3 build |
| [V1.8-RISC-V-C++.uf2](Portal%20Interface%20Engine/V1.8-RISC-V-C++.uf2) | Prebuilt RISC-V Hazard3 C++ firmware for flashing over USB |

## License 

The software in this folder is licensed under the [GPL-3.0 license](../LICENSE-SOFT), and the hardware design files in this repository are licensed under [CERN-OHL-W-2.0](../LICENSE-HARD).



--- 

<div align="center">
<a href="https://micropython.org/"><img src="https://img.shields.io/badge/MicroPython-2B2728?style=for-the-badge&amp;logo=micropython&amp;logoColor=white" alt="MicroPython"></a> <a href="https://isocpp.org/"><img src="https://img.shields.io/badge/C%2B%2B-00599C?style=for-the-badge&amp;logo=c%2B%2B&amp;logoColor=white" alt="C++"></a>
</div>
