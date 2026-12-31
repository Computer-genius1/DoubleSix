# How the changes to Apple's files were made

These scripts moved Skeuse's changes from the iPhone SE (n69) to the iPhone 6 (n61). The results ship as `files/kernel.delta`
and as the differences in `release/overlay.tar`, so installing DoubleSix does not need them.

They were run one at a time, each on the output of the one before, and need `capstone`, `numpy` and some also Skeuse's own
`tools/` folder on the Python path. `n69.raw` and `n61.raw` are the unpacked iOS 10.2.1 kernels of both phones, which you have to
get from Apple's firmware yourself. There is no script that runs them all in order.
