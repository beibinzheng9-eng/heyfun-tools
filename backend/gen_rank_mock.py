import json

avatars = [
    "https://basic-album.test.ggamelink.com/gl_ba/default_head2.png",
    "https://basic-album.test.ggamelink.com/gl_ba/default_head7.png",
]
frame_with = {
    "propEffect": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png",
    "propEffectType": 0,
    "propIcon": "https://basic-album.test.ggamelink.com/gl_ba/avatar_frame_charm_1_10.png",
    "propId": "v1_avatar_frame_cA3mK7pQ",
}
frame_none = {"propEffect": None, "propEffectType": None, "propIcon": None, "propId": None}


def get_contribution(level):
    if level > 80:
        bg = "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_81-100.png"
        badge = "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_81-100.png"
    elif level > 50:
        bg = "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_51-80.png"
        badge = "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_51-80.png"
    else:
        bg = "https://basic-album.test.ggamelink.com/gl_ba/wealth_background_1-50.png"
        badge = "https://basic-album.test.ggamelink.com/gl_ba/wealth_badge_1-50.png"
    return {"badgeType": 2, "level": level, "levelBackground": bg, "levelBadge": badge}


items = []
for i in range(1, 111):
    gold = max(100, 15000 - (i - 1) * 135)
    level = max(1, 110 - i)
    avatar = avatars[(i - 1) % 2]
    frame = frame_with if i % 2 == 1 else frame_none
    items.append({
        "goldAmount": gold,
        "ranking": i,
        "userInfo": {
            "avatar": avatar,
            "avatarFrame": frame,
            "contribution": get_contribution(level),
            "nation": "CN",
            "nationIcon": "https://basic-album.test.ggamelink.com/gl_ba/Other.png",
            "nickName": f"player{str(i).zfill(3)}",
            "uuid": f"uuid_rank_{str(i).zfill(3)}",
        },
    })

result = {
    "info": {
        "data": {
            "list": items,
            "rankEndMs": 1777496400000,
        },
        "extra": None,
    },
    "response_status": "success",
    "msg": "",
}

print(json.dumps(result, ensure_ascii=False, indent=2))
