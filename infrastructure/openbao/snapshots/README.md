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

The test runs in a container without a network, on a computer with Docker, so it cannot touch production.

1. Copy the newest snapshot from `hp-worker-01`. It is in `/var/lib/local-path-provisioner/`, in the folder that ends with `_openbao_openbao-snapshots`, and only root can read it. Save it as `raft.snap` in an empty folder, and open a terminal there.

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

3. In the container, set it up with a temporary key and load the snapshot. `-force` is needed because the snapshot has other keys:

   ```bash
   bao operator init -key-shares=1 -key-threshold=1   # prints a temporary key and token
   bao operator unseal                                # the temporary key
   printf 'Token: '; read -rs BAO_TOKEN; export BAO_TOKEN   # the temporary token
   bao operator raft snapshot restore -force /raft.snap
   ```

4. The production keys apply now. Run `bao operator unseal` three times, each time with a different **production** share. `bao status` must then show `Sealed false`.

5. Check the content with a production admin token. This lists names, not values:

   ```bash
   printf 'Token: '; read -rs BAO_TOKEN; export BAO_TOKEN
   bao kv list secret/freellmapi
   exit
   ```

6. Clean up, because the container now holds every secret:

   ```bash
   docker rm -f -v bao-test && rm -f raft.snap
   ```

7. Add a line to the table.

| Date | Snapshot | Result |
|---|---|---|
| | | No test yet |

## Restore production

Only when the data is lost or damaged. If OpenBao still works, take a snapshot first.

1. Start OpenBao with an empty volume and initialize it, as in step 3 of the test. Skip this when the existing instance still runs.
2. Copy the snapshot into the pod: `kubectl cp raft.snap openbao/openbao-restore-0:/tmp/raft.snap`
3. Run `bao operator raft snapshot restore -force /tmp/raft.snap` in the pod, and unseal with three production shares.
4. Delete `/tmp/raft.snap` in the pod.
5. Check that the ExternalSecrets are ready: `kubectl get externalsecrets -A`
