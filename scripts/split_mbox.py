#!/usr/bin/env python3
"""Split a mail mbox (e.g. patchew / lore series) into one decoded patch file per mail.

Usage: split_mbox.py <mbox> <outdir>
Writes <outdir>/NN.patch (quoted-printable / base64 decoded).
"""
import mailbox
import sys


def main() -> int:
    mbox_path, outdir = sys.argv[1], sys.argv[2]
    mb = mailbox.mbox(mbox_path)
    n = 0
    for i, m in enumerate(mb):
        part = m
        if m.is_multipart():
            for p in m.walk():
                if p.get_content_type() == 'text/plain':
                    part = p
                    break
        body = part.get_payload(decode=True) or b''
        path = f'{outdir}/{i + 1:02d}.patch'
        with open(path, 'wb') as f:
            f.write(body)
        n += 1
        subj = (m.get('Subject') or '').split(']')[-1].strip()
        print(i + 1, len(body), subj[:80])
    print(f'split {n} patches -> {outdir}')
    return 0 if n else 1


if __name__ == '__main__':
    sys.exit(main())
