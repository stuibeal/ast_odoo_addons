sudo -u odoo /opt/odoo/venv/bin/python /opt/odoo/odoo/odoo-bin -c /etc/odoo.conf -d odoo_prod -u pos_cash_move_reason --stop-after-init
sudo systemctl restart odoo

