#!/bin/sh
set -eu
cd /var/www/html
export DB_CONNECTION=mariadb DB_HOST=127.0.0.1 DB_DATABASE=yy_testing DB_USERNAME=yy_testing APP_ENV=testing DB_PORT=3306
export DB_PASSWORD="$(cat /test.secret)" APP_KEY="base64:$(php -r 'echo base64_encode(random_bytes(32));')" APP_URL=https://desk.yystudio.com.cn
export SESSION_DRIVER=array CACHE_STORE=array QUEUE_CONNECTION=sync MAIL_MAILER=array LOG_CHANNEL=null APP_DEBUG=false BCRYPT_ROUNDS=5
if test -f /stage/server/install.php;then
 php /stage/server/install.php /var/www/html /stage/server
fi
php artisan migrate --force >/tmp/migration.out || { grep -E 'In .*php line|FAIL|SQLSTATE\[' /tmp/migration.out | cut -c1-80 |tail -4; exit 1; }
php artisan route:cache
php artisan view:cache >/dev/null
php /stage/test/accept.php
