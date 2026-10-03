# Deploying the hub


## First deploy


1. In `group_vars/nas/vars.yml`: add the `photos` entry to `copyparty_service_accounts`, the `proofs_*` settings, and the two `photos.<your domain>` rules in `cloudflared_ingress`. `vars.yml.example` has all three.
2. In the vault (`ansible-vault edit group_vars/nas/vault.yml`): `vault_copyparty_photos_pass`, `vault_proofs_password`, `vault_proofs_secret_key` (`openssl rand -base64 48`), and optionally `vault_proofs_alert_urls`.
3. `ansible-playbook site.yml --tags copyparty,proofs,cloudflared,backup --ask-vault-pass`.

The owner pages are then at `http://<pi>:8100` on the LAN, tailnet or direct cable, and share links at `https://photos.<your domain>/e/…`.


## Updating

Rerun the `proofs` tag. It copies `local/proofs` to the Pi and rebuilds the image there. The hub applies new database migrations when it starts.

## Recovery

| Lost | Do |
|---|---|
| The database | Restore the newest `proofs-db-*.sqlite` from the NAS's service dumps into the data folder as `proofs.db`. With no backup: mount the photos volume where the importer runs, set `IMPORTER_NAS_MOUNT`, and run `proofs reindex`. Everything comes back unshared and undecided. |
| Previews or face models | Nothing: models download again; previews come back with `proofs reindex` after deleting the affected events. |
