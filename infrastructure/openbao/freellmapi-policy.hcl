path "secret/data/freellmapi/*" {
  capabilities = ["read"]
}

path "sys/mounts/secret" {
  capabilities = ["read"]
}
