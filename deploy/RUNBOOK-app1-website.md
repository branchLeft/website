# Runbook — the website stack on `app1`

What puts `deploy/compose.yml` and the stack's secret onto `app1`, so CI's
digest deploys (`.github/workflows/ci.yml`'s `deploy` job) have something to
restart, and how the CI deploy key is rotated.

The host side is the Ansible role `website_app1` in
[`branchLeft/shared-infra`](https://github.com/branchLeft/shared-infra)
(`ansible/roles/website_app1`, with its README), applied to `app1` by the gated
delivery (`ansible/playbooks/app1.yml`). The stack's files are not written by hand. This
repo owns the container definition, not the host.

What the role does and what stays outside it:

| Was a hand step                                                        | Now                                                                               |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Write `/etc/branchleft/website.env` (the four `CONTACT_SMTP_*` values) | `website_app1` writes it, root `0600`, from the host's inputs file.               |
| Create `/opt/branchleft/website` and copy `compose.yml` into it        | `website_app1` does both, root-owned.                                             |
| `systemctl enable branchleft-compose@website`                          | `website_app1` enables the unit and does not start it.                            |
| Pin an image digest and restart the stack                              | Still CI's `deploy` job, over SSH (step 3). The role is given no image on `app1`. |

The CI deploy job still holds the deploy SSH key and pins the host key. They go
when the signed-image route replaces the SSH deploy, which needs the host
applier (`promote_host`) switched on and the website's ledger entries written
([ISSUE branchLeft/workspace#3132](https://github.com/branchLeft/workspace/issues/3132)).
Until then, do not remove them from the workflow.

Run every command from the root of a `branchLeft/website` checkout.

## What has to be true first

The host is provisioned with Docker, `branchleft-compose@.service`,
`/usr/local/sbin/branchleft-deploy` and the `deploy` account, and `app1` is
pulling its playbook from `shared-infra`. Host details (addresses, the
owner's access key) are in the private `branchLeft/ops-docs` repository, not
here.

## 1. Check the host holds what the role delivers

Nothing is written by hand. The one owner step behind it is the host's inputs
file (`/etc/branchleft/host-inputs.json`, root-only), which holds the four
`CONTACT_SMTP_*` values; it is placed and rotated with
`ansible/tools/seed_host_inputs.py` in `shared-infra`, and the `host_inputs`
role's README says how. To change the SMTP values, change that file and let the
gated apply run. The submission account is the dedicated send-as-only one;
rotate it on the mail host only if it needs to change, never here.

After a gated apply of `app1`, on the host:

```bash
ls -l /etc/branchleft/website.env /opt/branchleft/website/compose.yml
systemctl is-enabled branchleft-compose@website
```

Expect `-rw-------` `root root` for the first file, `-rw-r--r--` `root root`
for the second, and `enabled`.

## 2. Make the package public (first push only)

`ghcr.io/branchleft/website` must be a **public** package before the first
deploy succeeds: `docker compose pull` runs as root with no registry credential
on this host, the same posture every other estate host takes. First push only:
<https://github.com/orgs/branchLeft/packages/container/website/settings>,
"Change package visibility", choose Public, confirm. This is a platform-owner
action; there is no reviewed path to it.

## 3. Deploy the image

CI's `deploy` job (push to `main`) does this. It attests the pushed digest,
then runs `branchleft-deploy website ghcr.io/branchleft/website@<DIGEST>` as
the `deploy` account. `branchleft-deploy` refuses a digest that is not
attested by this repository's `ci.yml` on `refs/heads/main`. For the very first
run, or to confirm the account works before trusting CI with it, run the same
command as `deploy` on the host:

```bash
sudo -n /usr/local/sbin/branchleft-deploy website ghcr.io/branchleft/website@<DIGEST>
```

Expect `branchleft-deploy: website now pinned to ghcr.io/branchleft/website@<DIGEST>`.

### Roll back to an older commit

A push to `main` deploys its head. To put an older commit on `app1`, dispatch the
same workflow from `main` with the full sha of a commit that is on `main`:

```bash
gh workflow run ci.yml --ref main -f commit=<SHA> -f allow-older-commit=true
```

or use the Run workflow button on the CI workflow, with `main` selected and the same two
inputs. More than the deploy job runs: the dispatch skips the checks and end-to-end jobs,
but `build` still runs, then `scan` (the image scan of that commit's image), then `deploy`,
which moves `latest` to the image, attests it and pins `app1` to its digest. The image scan
can block a rollback: if it fails on the older commit's image, `deploy` does not run and
`app1` stays on its current digest, so a rollback to a commit with a known finding needs
that finding cleared first. With `allow-older-commit` left false, the dispatch deploys only
the head of `main`.

The dispatch refuses a commit whose typecheck and end-to-end jobs did not both succeed on
its own push to `main`, whatever the flag says.

The attestation of a rolled-back image names the head of `main`, the commit the run started
from. The commit it was built from is its image tag.

A rollback does not last by itself. A deploy of `main`'s head that is still waiting, or is
re-run later, puts the rolled-back change back. Reject or cancel any waiting deploy first,
do not re-run one afterwards, and revert the change on `main` before the next merge.

## 4. Verify

On the host:

```bash
docker ps --filter label=com.docker.compose.project=website
curl -fsS --max-time 10 http://<APP1_PRIVATE_ADDRESS>:8080/ -o /dev/null && echo app-ok
curl -fsS --max-time 10 http://<APP1_PRIVATE_ADDRESS>:9092/metrics
```

`<APP1_PRIVATE_ADDRESS>` is in `branchLeft/ops-docs`. Expect two containers
`Up`, `app-ok`, and a `branchleft_website_contact_form_send_failures_total`
line reading `0` on a freshly deployed stack. The role's own smoke test covers
the app port only; the metrics line stays a check here.

## Rotating the CI deploy key

The website's CI uses the unscoped, host-level `deploy` key, shared by every
service CI deploys to a given host, not a per-repository slot key. The host
side stays the procedure in `shared-infra/hetzner/RUNBOOK-provision-host.md`,
"Rotating the deploy key": generate, append, prove, replace the
`HETZNER_APP1_DEPLOY_SSH_KEY` secret on **every** repository that deploys to
`app1`, then remove the old line. `app1` has one deployer today
(`branchLeft/website`); update this list as more land. The `deploy_slot_keys`
role manages slot keys only and does not touch this key. The key and its
secret are retired with the SSH deploy
([ISSUE branchLeft/workspace#3132](https://github.com/branchLeft/workspace/issues/3132)).
