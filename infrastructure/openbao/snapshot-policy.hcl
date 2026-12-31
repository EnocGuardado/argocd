# Lets the snapshot job read one encrypted copy of everything, and nothing else.
path "sys/storage/raft/snapshot" {
  capabilities = ["read"]
}
