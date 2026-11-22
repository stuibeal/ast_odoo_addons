#!/bin/bash
echo "Modul " $1 " wird aktualisiert, odoo neu gestartet."
echo "OCB, DB odoo_prod"

sudo -u odoo /opt/odoo/venv/bin/python /opt/odoo/ocb/odoo-bin -c /etc/odoo.conf -d odoo_prod -u $1 --stop-after-init
sudo systemctl restart odoo

