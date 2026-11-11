"""Configuration database identity shared by the app and standalone helpers."""

CONFIG_DATABASE_ID = 1380142387
# Schema 3 added only the retired WebDAV approval table. Existing databases
# remain usable by all readers. New databases use schema 2.
CONFIG_DATABASE_VERSIONS = (1, 2, 3)
