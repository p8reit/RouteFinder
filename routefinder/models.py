from django.db import models


class RouteRole(models.Model):
    id = models.BigAutoField(primary_key=True)
    guild_id = models.PositiveBigIntegerField()
    role_id = models.PositiveBigIntegerField()

    class Meta:
        unique_together = (("guild_id", "role_id"),)


class DailyUsage(models.Model):
    id = models.BigAutoField(primary_key=True)
    guild_id = models.PositiveBigIntegerField()
    day = models.DateField()
    discord_id = models.PositiveBigIntegerField()
    command = models.CharField(max_length=16)
    count = models.PositiveBigIntegerField(default=0)

    class Meta:
        unique_together = (("guild_id", "day", "discord_id", "command"),)
