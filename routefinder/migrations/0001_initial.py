from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='DailyUsage',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('guild_id', models.PositiveBigIntegerField()),
                ('day', models.DateField()),
                ('discord_id', models.PositiveBigIntegerField()),
                ('command', models.CharField(max_length=16)),
                ('count', models.PositiveBigIntegerField(default=0)),
            ],
            options={
                'unique_together': {('guild_id', 'day', 'discord_id', 'command')},
            },
        ),
        migrations.CreateModel(
            name='RouteRole',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('guild_id', models.PositiveBigIntegerField()),
                ('role_id', models.PositiveBigIntegerField()),
            ],
            options={
                'unique_together': {('guild_id', 'role_id')},
            },
        ),
    ]
