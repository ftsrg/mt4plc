# Reference fixtures: origin and licences

The reference projects are test data. Each one wraps a function block under test, taken from a
public source, in a CODESYS 4 project with CoUnit tests made for the measurement campaign. The
third-party source code keeps its own licence, listed here; everything else in these folders
(the project files, the test FBs, the plan CSVs, `expected.toml`, the recorded tool outputs) is
part of mt4plc and under its licence (Apache-2.0).

| Fixture | Third-party code | Source | Licence |
|---|---|---|---|
| R1 `R1_g4ltl_ex4` | `G4LTL_Example_IndustrialAutomation_Example4` | G4LTL-ST examples, C.-H. Cheng et al., <https://sourceforge.net/projects/g4ltl/> | GNU GPL v3 |
| R2 `R2_gen_bit` | `GEN_BIT` and the OSCAT helpers under `INCLUDE/` | OSCAT BASIC, <http://www.oscat.de>, through H. Koziolek's LLM-CodeGen-TestGen, <https://github.com/hkoziolek/LLM-CodeGen-TestGen> | OSCAT licence (free use; redistribution free of charge with a reference to www.oscat.de) |
| R3 `R3_ft_avg` | `FT_AVG`, `DELAY`, `INC1`, `oscat_delay_buf` | OSCAT BASIC, <http://www.oscat.de>, through the PLC-BEAD dataset, <https://github.com/AICPS/PLCBEAD_PLCEmbed> | OSCAT licence (as R2) |
| R4 `R4_gen_sin` | `GEN_SIN` and the OSCAT helpers under `INCLUDE/` | OSCAT BASIC, through LLM-CodeGen-TestGen (as R2) | OSCAT licence (as R2) |
| R5 `R5_dec_to_hex` | `DEC_TO_HEX` | H. Koziolek's LLM-CodeGen-TestGen, <https://github.com/hkoziolek/LLM-CodeGen-TestGen> | Apache-2.0 |
| R6 `R6_handmade` | none | written for mt4plc | Apache-2.0 |
| `SampleObjects` | none | written for mt4plc | Apache-2.0 |

The recorded PLCverif outputs under `*/plcverif/` were produced by PLCverif from these sources and
follow the licence of the fixture they belong to.

Not included: the CODESYS libraries (CoUnit and the standard libraries, fetched by
`c4-cli library restore`) and the CODESYS device descriptions (copied from the local installation
by `tests/device_cache.py`). The `Libraries.lock.json` files only name them.
