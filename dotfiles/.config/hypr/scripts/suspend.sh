#!/usr/bin/env bash
# Put the machine to sleep. Plain suspend, unless `floral hibernate on` is set:
# then suspend-then-hibernate (sleeps, and after a few hours on battery saves to
# disk and powers off). --now hibernates straight away (used at critical battery).
# Any other arguments go to systemctl, e.g. --check-inhibitors=no.
state=${XDG_STATE_HOME:-$HOME/.local/state}/floral/hibernate
now=0
[[ ${1:-} == --now ]] && { now=1; shift; }
can() {
  busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager "Can$1" 2>/dev/null \
    | grep -q '"yes"'
}
if [[ $(cat "$state" 2>/dev/null) == on ]]; then
  (( now )) && can Hibernate && exec systemctl hibernate "$@"
  can SuspendThenHibernate && exec systemctl suspend-then-hibernate "$@"
fi
exec systemctl suspend "$@"
