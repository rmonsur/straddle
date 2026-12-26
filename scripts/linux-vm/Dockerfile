# An x86-64 Debian kernel under QEMU, for tests that need userfaultfd: the
# kernel of Docker Desktop is built without it.
FROM debian:trixie-slim
RUN dpkg --add-architecture amd64 && apt-get update \
 && apt-get install -y --no-install-recommends qemu-system-x86 cpio \
 && cd /tmp && apt-get download busybox-static:amd64 \
 && apt-get download "$(apt-cache depends linux-image-cloud-amd64:amd64 | sed -n 's/.*Depends: \(linux-image-[0-9][^ ]*\).*/\1/p' | head -1)" \
 && for package in *.deb; do dpkg -x "$package" /guest; done \
 && rm -rf /tmp/*.deb /var/lib/apt/lists/* && cp /guest/boot/vmlinuz-* /kernel \
 && grep USERFAULTFD /guest/boot/config-*
COPY run /run-guest
ENTRYPOINT ["/run-guest"]
