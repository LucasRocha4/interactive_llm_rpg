from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("app", "0002_popular_catalogo_de_itens")]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="tema_inicial",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="campaign",
            name="abertura",
            field=models.TextField(blank=True),
        ),
    ]
