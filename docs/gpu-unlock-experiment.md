# GPU unlock experiment

The experiment installed `gpu-unlock-dkms` and `gpu-unlock-firmware` version
2.0.0-1 from the local checkout at `~/Probe/gpu-unlock`. Its origin was
https://github.com/Zagitta/gpu-unlock and the checkout was clean at commit
`7eb51bccae0a0b7e599e084d971170e9a1e82d0c` when recorded.

The DKMS module was installed for both `linux` and `linux-lts`. The package
added `/etc/mkinitcpio.conf.d/zz-gpu-unlock.conf` to load it before NVIDIA.
The running kernel command line did not contain `gpu_unlock.targets`, so the
module was not opted in on that boot. The project's README describes the
opt-in, build, and supported GPUs; check current compatibility before reuse.
Its documented Arch installation is `make install-arch` from the checkout,
followed by configuring `gpu_unlock.targets` and rebuilding boot images as
appropriate. The project states that Blackwell GPUs are unsupported.

The packages include firmware generated from pinned NVIDIA 610.43.03 inputs;
this is not necessarily the installed driver version. Package removal and
regeneration of both initramfs images are needed to remove the early boot
integration. Reboot to unload the running module.
