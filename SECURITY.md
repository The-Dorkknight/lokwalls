# Security

LoK Walls runs on your own computer, reads G-code files and slicer settings, and never uses the network.

The installer puts a command into copies of your PrusaSlicer and OrcaSlicer print profiles so the slicer runs `~/.lokwalls/lokwalls.py` on every export. Anyone who can change that file can run code as you, which is true of every post-processing script. Keep the folder writable only by you.

## Reporting a vulnerability

Please report security problems privately through GitHub: open <https://github.com/The-Dorkknight/lokwalls/security/advisories/new> (the **Security** tab of the repository, then **Report a vulnerability**). Please do not open a public issue for them.

Say which version you used (`python3 install.py --version`), your operating system and slicer, and how to reproduce the problem.

This is a spare-time project with no guaranteed response time. Only the newest version is looked after.

## Not a safety device

FlatLock changes how much plastic some inner walls get; PinLoK adds stops that push plastic into the infill; EpoxyLoK leaves holes for you to fill with epoxy, which has its own safety sheet: read it. A printer is a hot machine with moving parts. Never leave a print unattended because of anything this software says or does.
