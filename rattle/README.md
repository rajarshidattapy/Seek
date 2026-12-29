# Rattle: not implemented yet

There is no Rattle program here, and no Rattle numbers in the results, because its compiler could not be
built on the machine used for this study.

Checked against [anthropics/rattle](https://github.com/anthropics/rattle) at `3237c14` (17 December 2026):

- There are no releases or prebuilt compilers. It has to be bootstrapped from source, which its README
  puts at four to six hours on 12 cores with **32 GiB of memory**. This machine has 15.7 GB, and WSL2 gets
  half of that. Even using a finished compiler asks for 16 GiB.
- It targets x86-64 Linux only, so it would run under WSL2 and never as a native Windows program.
- The library is not an obstacle. Its `std` has `read_dir`, `symlink_metadata`, `TcpStream`, `Instant` and
  `f32` square roots, which is all that Seek needs.

To add it, bootstrap the compiler on a machine with 32 GiB (`rattle/bootstrap.sh`), copy `build/rattle` and
the built library here, implement [the contract](../docs/contract.md), and put the program at
`~/seek-build/rattle/seek`. `check.py` and `bench.py` then pick it up without changes.
