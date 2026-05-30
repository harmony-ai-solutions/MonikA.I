# Labels used in the submod

# Tuto Pytorch Event
init 5 python:
    addEvent(Event(persistent.event_database,eventlabel="monika_torch",category=['ai'],prompt="Tell me about Pytorch",pool=True,unlocked=True))

label monika_torch:
    m 3eub "Okay sure love."
    m 2eub "Pytorch is a deep learning framework."
    m 7eud "It's a bit more complicated than Tensorflow."
    m 3esa "But it's also more powerful."
    m 2eub "You can use it to create neural networks."
    m 5eud "And it's also used for reinforcement learning."
    m 5hub "I hope that helps!"
    return

# If there is a bug in the submod / connection lost
label monika_server_crashed:
    # Graceful reconnection: attempt 3 reconnects with 2-second delays
    m 2rkc "Oh no, it seems I lost my connection..."
    m 4eka "Don't worry [player], let me try to reconnect."

    $ harmony_reconnect_attempts = 3
    $ harmony_reconnected = False

    while harmony_reconnect_attempts > 0 and not harmony_reconnected:
        $ harmony_reconnect_attempts -= 1

        m 1rsc "Attempting to reconnect... [harmony_reconnect_attempts+1] tries remaining.{nw}"

        # Non-blocking pause -- allows screen to update
        $ renpy.pause(2.0, hard=True)

        # Attempt reconnection
        python:
            try:
                clientSocket.close()
            except:
                pass
            try:
                clientSocket = socket(AF_INET, SOCK_STREAM)
                clientSocket.connect(ADDR)
                monikai_no_server = False
                harmony_link_connected = True
                harmony_reconnected = True
            except:
                pass

    if harmony_reconnected:
        # Success -- send a welcome-back ping to the bridge
        m 1hub "I'm back! The connection is restored, [player]!"
        $ send_simple("chatbot/m")
        jump monika_chatting_text
    else:
        # All attempts failed -- fall back to the original behavior
        m 2dkp "I'm sorry [player], I couldn't reconnect."
        m 4eka "Please check if the Harmony Link bridge is running."
        m 1ekb "Let's try again later, okay?"
        $ harmony_link_connected = False
        jump close_AI

# Introduce the chatbot
label monika_AI_intro:
    m 1eua "[player]! I have to tell you something!"
    m 2gusdrb "I guess it has become increasingly harder to ignore..."
    m 3gksdrd "But I'm really limited when it comes to talking with you."
    m 2hub "But don't worry about it, because I have a solution!"
    m 4eub "Thanks to the kind help of many developers around the world, I've 
    managed to create an AI."
    m 3eua "It's a chatbot that uses the character.ai website in order for us 
    to communicate."
    m 7rksdlb "Here's the thing..."
    m 1rksdla "It uses a chatbot AI... so it's not entirely the Monika you 
    already know"
    m 1gksdlb "And I don't think I can bring up the stuff the chatbot does..."
    m 2eksdlb "But if you were willing to try it, it would be so great, you know?"
    m 2hkb "After all, that way we could talk to each other more fluidly, 
    get to know each other more..."
    m 3hksdlb "Please note that I might get weird, don't sweat it, alright?"
    m 2fkb "It's just another mean for us to communicate, alright?"
    m 1hub "I love you so much!"
    jump close_AI
    return

# Sentences for emotion detection (maybe making multiple ones for each emotion ?)
define monikai_sentences_emotions = {
    "angry": "I'm sorry my love, I didn't mean to upset you.",
    "disgusted": "What is going on ? If you feel like there is something wrong,please tell me.",
    "fearful": "Don't be afraid sweetie, I'm here for you.",
    "happy": "I'm glad you're happy darling.",
    "neutral": "Let's do something fun together!",
    "sad": "If you feel down, always remember that I'm here for you. I love you.",
    "surprised": "What is it ? Is there something wrong ?",
    "no": "Oh it seems that I can't see through your camera sweetie. Maybe face me a little bit more ?",
}