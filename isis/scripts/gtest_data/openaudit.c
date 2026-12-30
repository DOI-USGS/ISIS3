/*
 * Logs every open()/fopen() of a path containing $ISIS_OPEN_AUDIT_MATCH to
 * $ISIS_OPEN_AUDIT as "<ISIS_DATA_AUDIT_CONTEXT>\t<path>\n".
 *
 * Developer tool for build_gtest_data.py: it records files read by code that
 * bypasses ISIS's own audit hooks (CSPICE furnsh calls in fixtures, Bullet
 * DSK reads, CSV calibration tables, ...).
 *
 *   macOS: cc -dynamiclib -O2 -o libopenaudit.dylib openaudit.c
 *          DYLD_INSERT_LIBRARIES=$PWD/libopenaudit.dylib runISISTests ...
 *   Linux: cc -shared -fPIC -O2 -o libopenaudit.so openaudit.c -ldl
 *          LD_PRELOAD=$PWD/libopenaudit.so runISISTests ...
 *
 * Programs started through /bin/sh are not covered on macOS (SIP strips
 * DYLD_* variables); ISIS's kernel and read audits cover those.
 *
 * This is free and unencumbered software released into the public domain.
 * SPDX-License-Identifier: CC0-1.0
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifdef __APPLE__
#define REAL_OPEN open
#define REAL_FOPEN fopen
#else
static int (*real_open)(const char *, int, ...);
static FILE *(*real_fopen)(const char *, const char *);
#define REAL_OPEN (real_open ? real_open : (real_open = dlsym(RTLD_NEXT, "open")))
#define REAL_FOPEN (real_fopen ? real_fopen : (real_fopen = dlsym(RTLD_NEXT, "fopen")))
#endif

static void log_path(const char *path) {
  const char *out = getenv("ISIS_OPEN_AUDIT");
  const char *match = getenv("ISIS_OPEN_AUDIT_MATCH");
  if (!path || !out || !match || !strstr(path, match)) return;
  const char *ctx = getenv("ISIS_DATA_AUDIT_CONTEXT");
  char buf[4096];
  int n = snprintf(buf, sizeof buf, "%s\t%s\n", ctx ? ctx : "", path);
  if (n <= 0) return;
  if (n >= (int)sizeof buf) n = sizeof buf - 1;
  int fd = REAL_OPEN(out, O_WRONLY | O_APPEND | O_CREAT, 0644);
  if (fd >= 0) {
    ssize_t ignored = write(fd, buf, n);
    (void)ignored;
    close(fd);
  }
}

#ifdef __APPLE__
static int audit_open(const char *path, int flags, ...) {
#else
int open(const char *path, int flags, ...) {
#endif
  int mode = 0;
  if (flags & O_CREAT) {
    va_list args;
    va_start(args, flags);
    mode = va_arg(args, int);
    va_end(args);
  }
  log_path(path);
  return REAL_OPEN(path, flags, mode);
}

#ifdef __APPLE__
static FILE *audit_fopen(const char *path, const char *mode) {
#else
FILE *fopen(const char *path, const char *mode) {
#endif
  log_path(path);
  return REAL_FOPEN(path, mode);
}

#ifdef __APPLE__
__attribute__((used)) static struct { const void *replacement; const void *original; }
interposers[] __attribute__((section("__DATA,__interpose"))) = {
  {(const void *)audit_open, (const void *)open},
  {(const void *)audit_fopen, (const void *)fopen},
};
#endif
