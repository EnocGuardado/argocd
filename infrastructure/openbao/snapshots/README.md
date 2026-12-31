# OpenBao snapshots

The CronJob `openbao-snapshot` saves a Raft snapshot every day at 09:20 UTC, checks it, and keeps the newest 30.

| Item | Value |
|---|---|
| Location | PVC `openbao-snapshots` on `hp-worker-01`. OpenBao itself runs on `rke2-worker-01`, on other hardware |
| Access | Kubernetes login as role `snapshot`, valid for 5 minutes. The policy can only read a snapshot |
| Alert | `OpenBaoSnapshotMissing`, when no run succeeded for 36 hours |

A snapshot is encrypted, but it holds every secret. Together with three unseal shares it can be read, so never store the two in the same place.

**Limit:** the snapshots do not leave the house. They survive the loss of a node or of the Proxmox host, not a fire or a theft. A copy elsewhere is a later step.

## Set up OpenBao once

Do this before the first run. Open a shell in the server pod:

```bash
kubectl exec -it -n openbao openbao-restore-0 -- sh
```

Then run the following. `read` keeps the admin token off the screen and out of the shell history.

```bash
export BAO_CACERT=/openbao/tls/ca.crt BAO_TLS_SERVER_NAME=openbao-restore.openbao.svc
printf 'Token: '; read -rs BAO_TOKEN; export BAO_TOKEN

bao policy write snapshot - <<'EOF'
path "sys/storage/raft/snapshot" {
  capabilities = ["read"]
}
EOF

bao write auth/kubernetes/role/snapshot \
  bound_service_account_names=openbao-snapshot \
  bound_service_account_namespaces=openbao \
  audience=openbao \
  token_policies=snapshot \
  token_no_default_policy=true \
  token_ttl=5m token_max_ttl=5m

exit
```

The policy is the same as [`snapshot-policy.hcl`](../snapshot-policy.hcl).

## Take a snapshot now

```bash
job=openbao-snapshot-$(date +%s)
kubectl create job -n openbao --from=cronjob/openbao-snapshot "$job"
kubectl wait -n openbao --for=condition=complete --timeout=5m "job/$job"
kubectl logs -n openbao "job/$job"
```

The last line should start with `Saved openbao-`. The PVC stays `Pending` until this first run.

## Test a restore

A backup counts only once a restore has worked. Repeat this after every OpenBao upgrade, and at least every three months.

The test runs in a container without a network, on a computer with Docker, so it cannot touch production. Run the commands one at a time, because several ask for input.

1. Get the newest snapshot. On `hp-worker-01`, where only root can read it:

   ```bash
   sudo sh -c 'ls /var/lib/local-path-provisioner/*_openbao_openbao-snapshots/*.snap | tail -n 1'
   sudo install -m 600 -o "$USER" <the path that this printed> ~/raft.snap
   ```

   Copy `raft.snap` with `scp` to an empty folder on the computer with Docker, delete it on the node, and open a terminal in that folder.

2. Start an empty OpenBao of the same version as production:

   ```bash
   chmod 644 raft.snap
   docker run -d --name bao-test --network none \
     -v "$PWD/raft.snap:/raft.snap:ro" \
     -e BAO_ADDR=http://127.0.0.1:8200 \
     -e BAO_LOCAL_CONFIG='{"storage":{"raft":{"path":"/openbao/file","node_id":"test"}},"listener":{"tcp":{"address":"127.0.0.1:8200","tls_disable":true}},"api_addr":"http://127.0.0.1:8200","cluster_addr":"http://127.0.0.1:8201"}' \
     quay.io/openbao/openbao:2.7.3 server
   docker exec -it bao-test sh
   ```

3. In the container, set it up with a temporary key. The first command prints a temporary key and token, and the second asks for that key:

   ```bash
   bao operator init -key-shares=1 -key-threshold=1
   bao operator unseal
   ```

4. Enter the temporary token, then load the snapshot. `-force` is needed because the snapshot has other keys. No output means that it worked:

   ```bash
   printf 'Token: '; read -rs BAO_TOKEN; export BAO_TOKEN
   bao operator raft snapshot restore -force /raft.snap
   ```

5. The production keys apply now, and the temporary key and token no longer work. Run this three times, each time with a different **production** share, until it shows `Sealed false`:

   ```bash
   bao operator unseal
   ```

6. Enter a production admin token, then check the content. This lists names, not values:

   ```bash
   printf 'Token: '; read -rs BAO_TOKEN; export BAO_TOKEN
   bao kv list secret/freellmapi
   exit
   ```

7. Clean up, because the container now holds every secret:

   ```bash
   docker rm -f -v bao-test && rm -f raft.snap
   ```

8. Add a line to the table.

| Date | Snapshot | Result |
|---|---|---|
| 2026-12-31 | `openbao-20261231T153212Z.snap` | Passed: unsealed with three production shares, and the entries under `secret/freellmapi` were there |

## Restore production

Only when the data is lost or damaged. If OpenBao still works, take a snapshot first.

1. Start OpenBao with an empty volume and initialize it, as in step 3 of the test, then enter the temporary token. Skip this when the existing instance still runs.
2. Copy the snapshot into the pod: `kubectl cp raft.snap openbao/openbao-restore-0:/tmp/raft.snap`
3. Run `bao operator raft snapshot restore -force /tmp/raft.snap` in the pod, and unseal with three production shares.
4. Delete `/tmp/raft.snap` in the pod.
5. Check that the ExternalSecrets are ready: `kubectl get externalsecrets -A`
