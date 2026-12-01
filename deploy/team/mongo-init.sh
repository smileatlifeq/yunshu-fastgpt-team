#!/usr/bin/env bash
set -euo pipefail
mongo --host fastgpt-mongo --quiet \
  -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin --eval '
  try { rs.status(); } catch (error) {
    if (error.code !== 94) { throw error; }
    rs.initiate({_id:"rs0",members:[{_id:0,host:"fastgpt-mongo:27017"}]});
  }
  for (var attempt = 0; attempt < 120; attempt++) {
    if (db.isMaster().ismaster) { quit(0); }
    sleep(1000);
  }
  quit(1);
  '
