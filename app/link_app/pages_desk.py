"""Os comandos que vão para o celular pela Depuração por Wi-Fi."""


def action(app, name):
    return lambda: app.client.call('Action', '(sas)', name, [])
