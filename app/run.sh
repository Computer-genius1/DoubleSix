#!/bin/bash
# run.sh: what the app runs: doublesix.sh with the app's own Python and tools. Everything it makes goes to ~/DoubleSix.
set -euo pipefail
cd "$(dirname "$0")"; F="$HOME/DoubleSix"
export PATH=/usr/bin:/bin:/usr/sbin:/sbin PYTHON="$PWD/python-$(uname -m)/bin/python3" SSL_CERT_FILE=/etc/ssl/cert.pem DOUBLESIX_WORK="$F/work" DOUBLESIX_BIN="$F/bin"
unset PYTHONHOME PYTHONPATH
mkdir -p "$F/bin"; rsync -a SSHRD_Script "$F/bin/"   # it writes into its own folder, and the app must stay as it is
exec ./doublesix.sh
