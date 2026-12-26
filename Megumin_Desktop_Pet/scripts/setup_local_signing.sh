#!/bin/bash
# One-time provisioning for this Mac. No trust-store changes or private keys in the repo.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
name='Megumin Local Dev'
if security find-certificate -c "$name" >/dev/null 2>&1; then
    echo 'Megumin Local Dev already exists. Refusing to create a second signing identity.' >&2
    exit 1
fi
tmp="$(mktemp -d "${TMPDIR:-/private/tmp}/megumin-signing.XXXXXXXX")"
trap 'rm -f "$tmp"/{openssl.cnf,passphrase,private.pem,public.pem,identity.pem}; rmdir "$tmp"' EXIT
cat > "$tmp/openssl.cnf" <<'EOF'
[req]
distinguished_name = subject
x509_extensions = signing
prompt = no
[subject]
CN = Megumin Local Dev
[signing]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
subjectKeyIdentifier = hash
EOF
# Keep passphrases out of command arguments and the terminal. Only codesign is
# added to the key ACL. The imported signing key is non-exportable.
openssl rand -base64 32 > "$tmp/passphrase"
openssl req -new -x509 -newkey rsa:3072 -sha256 -days 3650 -config "$tmp/openssl.cnf" \
    -passout "file:$tmp/passphrase" -keyout "$tmp/private.pem" -out "$tmp/public.pem"
openssl rsa -in "$tmp/private.pem" -passin "file:$tmp/passphrase" -out "$tmp/identity.pem"
cat "$tmp/public.pem" >> "$tmp/identity.pem"
security import "$tmp/identity.pem" -k "$HOME/Library/Keychains/login.keychain-db" \
    -f pemseq -x -T /usr/bin/codesign
echo "Installed the local code-signing identity for this user."
