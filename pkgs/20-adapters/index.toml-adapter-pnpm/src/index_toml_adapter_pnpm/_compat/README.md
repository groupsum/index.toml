# Python 3.10 pnpm glob compatibility

The adapter uses the published wcmatch dependency on Python 3.11 and later.
Python 3.10 uses the following MIT-licensed source under this private namespace:

| Upstream wheel | SHA-256 |
| --- | --- |
| wcmatch-12.0.4-py3-none-any.whl | 3e61e404a90a8b6c8bca197fb9ad5f1accbb34ee206b63e0c588a2ab9aa05862 |
| bracex-3.2.4-py3-none-any.whl | 82e9e738b63fca213c33211d30b0b1ca330896a1091736e78da2c1bcda93ab30 |

Only the modules used by the pnpm glob implementation are included. The two
wcmatch imports of bracex resolve to the sibling copy. The wildcard compiler
uses the Python 3.10-compatible regex dependency to keep the atomic groups
emitted by upstream. Retain those groups when refreshing the vendor sources.
Each source package retains its original license.

For updates, compare the PyPI file hashes, refresh both copies and licenses,
and run the pnpm workspace tests against the frozen Python 3.10 and 3.11
environments. Remove this compatibility code when the adapter drops
Python 3.10.
